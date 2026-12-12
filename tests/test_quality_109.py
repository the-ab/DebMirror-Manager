# SPDX-License-Identifier: Apache-2.0
import datetime as dt
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock, patch

import pytest

from app import main as app
from tests.conftest import authenticate, make_user


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    for name in ("APP_DATA_DIR", "MIRROR_BASE", "APP_LOG_DIR", "APP_KEYRING_DIR", "APP_BACKUP_DIR",
                 "USER_SCRIPT_DIR", "IMPORT_SCRIPT_DIR", "SSH_DIR", "SSH_KEY_DIR"):
        path = tmp_path / name
        path.mkdir()
        monkeypatch.setattr(app, name, path)
    for name in ("DB_PATH", "SETTINGS_PATH", "NOTIFICATION_SECRET_KEY_PATH", "SSH_KNOWN_HOSTS_PATH"):
        monkeypatch.setattr(app, name, tmp_path / name)
    monkeypatch.setattr(app, "ensure_job_worker_thread", lambda: None)
    monkeypatch.setattr(app, "SCHEDULER_SCAN_SECONDS", 60)
    app.init_db()


def mirrors(n):
    now = app.now_iso()
    with app.db() as con:
        for i in range(1, n + 1):
            target = app.MIRROR_BASE / f"demo{i}"
            target.mkdir()
            con.execute("""INSERT INTO mirrors(name,host,target_path,dists,sections,archs,created_at,updated_at)
                VALUES (?, 'example.invalid', ?, 'stable','main','amd64',?,?)""",
                        (target.name, str(target), now, now))


def job(status="queued", dry=0, mid=None):
    with app.db() as con:
        return con.execute("""INSERT INTO jobs(mirror_id,mirror_name,status,dry_run,started_at,log_path,command)
            VALUES (?, 'demo', ?, ?, ?, ?, 'demo')""",
                           (mid, status, dry, app.now_iso(), str(app.APP_LOG_DIR / "demo.log"))).lastrowid


def test_storage_guard_filters_before_limit(monkeypatch):
    monkeypatch.setattr(app, "mirror_storage_guard_info", lambda: {"blocked": True})
    for _ in range(12):
        job()
    dry = job(dry=1)
    assert [j["id"] for j in app.next_queued_jobs()] == [dry]


def test_stopped_between_selection_and_claim(monkeypatch):
    jid = job()
    selected = app.next_queued_jobs()
    app.stop_job(jid)
    with patch.object(app, "next_queued_jobs", return_value=selected), \
         patch.object(threading.Thread, "start") as start, \
         patch.object(app.time, "sleep", side_effect=KeyboardInterrupt), pytest.raises(KeyboardInterrupt):
        app.job_worker_loop()
    start.assert_not_called()


def test_stopping_prevents_spawn():
    jid = job("starting")
    app.stop_job(jid)
    with patch.object(app.subprocess, "Popen") as popen:
        assert app.run_streamed_process_attempt(jid, ["demo"], None, {}, 0o077, app.now_iso())[0] < 0
    popen.assert_not_called()


def test_adjacent_slots_and_busy_targets(monkeypatch):
    mirrors(2)
    now = app.now_iso()
    with app.db() as con:
        con.execute("""INSERT INTO job_schedules(name,times,created_at,updated_at)
                     VALUES ('demo','12:01,12:00',?,?)""", (now, now))
    job("running", mid=2)
    monkeypatch.setattr(app, "build_debmirror_command", lambda *args, **kw: ["demo"])
    for minute, second in [(0, 5), (0, 40), (1, 5), (2, 5), (3, 5)]:
        monkeypatch.setattr(app, "local_now", lambda: dt.datetime(2026, 12, 12, 12, minute, second))
        app.scheduler_scan()
        with app.db() as con:
            con.execute("UPDATE jobs SET status='success'")
    with app.db() as con:
        assert [tuple(r) for r in con.execute(
            "SELECT mirror_id, count(*) FROM jobs WHERE source='schedule:1' GROUP BY mirror_id ORDER BY mirror_id"
        )] == [(1, 2), (2, 2)]


def test_dry_run_diagnosis_before_network():
    msg = "rsync: The server is configured to refuse --dry-run (-n)\nrsync error: error in socket IO"
    assert app.classify_job_error(msg, 25)["type"] == "rsync-dry-run"
    assert not app.classify_job_error(msg, 0)["type"]
    assert app.classify_job_error("rsync error: error in socket IO", 25)["type"] == "network"


def test_concurrent_layout_and_preferences(monkeypatch):
    loading = threading.Event()
    release = threading.Event()
    read = app.load_settings

    def controlled_read():
        values = read()
        if not loading.is_set():
            loading.set()
            assert release.wait(2)
        return values

    monkeypatch.setattr(app, "load_settings", controlled_read)
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(app.save_dashboard_layout_settings, {})
        assert loading.wait(2)
        second = pool.submit(app.save_app_setting_values, {"job_list_limit": 83})
        release.set()
        first.result()
        second.result()
    assert "dashboard_layout" in read() and read()["job_list_limit"] == 83
    assert app.log_retention_days() == app.log_retention_days()


@pytest.mark.parametrize("language", ["en", "de"])
def test_dashboard_query_count_is_bounded(client, monkeypatch, language):
    user = make_user("overview")
    app.update_user_preferences(user["id"], language, "dark")
    authenticate(client, user)
    mirrors(20)
    app.save_settings({"log_retention_days": 31})
    for i in range(1, 21):
        job("success", mid=i)
    queries = []
    connect = app.sqlite3.connect

    def traced(*args, **kwargs):
        con = connect(*args, **kwargs)
        con.set_trace_callback(lambda q: queries.append(q) if q.strip().startswith("SELECT") else None)
        return con

    monkeypatch.setattr(app.sqlite3, "connect", traced)
    response = client.get("/")
    assert response.status_code == 200 and b"demo20" in response.data
    assert len(queries) < 40
    assert app._OVERVIEW.get() is None


def test_overview_matches_live_data():
    mirrors(2)
    real = job("success", mid=1)
    job("success", dry=1, mid=1)
    job("starting", mid=2)
    now = app.now_iso()
    with app.db() as con:
        con.execute("UPDATE jobs SET finished_at=? WHERE id=?", (now, real))
        for mid, name in [(1, "local"), (None, "all")]:
            con.execute("INSERT INTO job_schedules(name,mirror_id,created_at,updated_at) VALUES (?,?,?,?)",
                        (name, mid, now, now))
        con.execute("""INSERT INTO job_schedules(name,job_kind,script_selection,script_names,created_at,updated_at)
                     VALUES ('picked','script','selected','item,other',?,?)""", (now, now))
        con.execute("""INSERT INTO jobs(mirror_name,job_type,script_name,status,started_at,log_path)
                     VALUES ('Demo','script','item','running',?,'demo')""", (now,))

    def gather():
        return (app.get_last_job(1), app.get_running_job_for_mirror(2),
                app.latest_size_changing_job_finished_at(mirror_id=1),
                app.list_relevant_schedules_for_mirror(1), app.list_relevant_schedules_for_script("item"),
                app.get_last_job_for_script("item"), app.get_running_job_for_script("item"))

    assert app.with_overview(gather)() == gather()
    assert gather()[2] == now


def test_starting_stream_and_resume(client):
    authenticate(client, make_user("stream"))
    jid = job("starting")
    path = app.APP_LOG_DIR / "demo.log"
    path.write_text("abc" + "ä" * 80000)
    with patch.object(app.time, "sleep"):
        response = client.get(f"/jobs/{jid}/stream", headers={"Last-Event-ID": "3"}, buffered=False)
        try:
            stream = iter(response.response)
            first = next(stream)
            assert b"abc" not in first and b"id: 131075" in first and b"event: log" in first
            assert b"event: log" in next(stream)
            assert b"starting" in next(stream)
            with app.db() as con:
                con.execute("UPDATE jobs SET status='success' WHERE id=?", (jid,))
            assert b"success" in next(stream)
        finally:
            response.close()


def check_id(name="test"):
    with app.db() as con:
        return con.execute("""INSERT INTO healthchecks(name,url,created_at,updated_at,failure_threshold,recovery_threshold)
                VALUES (?, 'https://example.invalid/', 'now','now',2,2)""", (name,)).lastrowid


def test_confirmations_and_bounded_history(monkeypatch, client):
    cid = check_id()
    alerts = []
    monkeypatch.setattr(app, "notification_settings", lambda: dict(
        enabled=True, on_healthcheck_error=True, on_healthcheck_recovery=True))
    monkeypatch.setattr(app, "send_notification", lambda subject, *args, **kwargs: alerts.append(subject))
    for success in [False, True, False, False, False, True, False, True, True] + [True] * 16:
        with patch.object(app, "_run_healthcheck_probe", return_value=dict(ok=success, latency_ms=27, error="")):
            app.run_healthcheck_once(app.get_healthcheck(cid))
    assert len(alerts) == 2 and "Fehler" in alerts[0] and "wieder erreichbar" in alerts[1]
    assert len(app.healthcheck_history()[cid]) == 20
    assert app.healthcheck_history()[cid][0]["latency_ms"] == 27
    authenticate(client, make_user("monitor"))
    body = client.get("/healthchecks").get_data(as_text=True)
    assert "Check history" in body and "Consecutive successes" in body
    with app.db() as con:
        con.execute("UPDATE healthchecks SET url='https://other.invalid/' WHERE id=?", (cid,))
    assert not app.healthcheck_history() and app.get_healthcheck(cid)["last_ok"] is None


def test_check_parallelism_and_duplicate_guard(monkeypatch):
    ids = [check_id(str(i)) for i in range(6)]
    lock = threading.Lock()
    ready = threading.Event()
    release = threading.Event()
    calls = []

    def probe(check, *_args):
        with lock:
            calls.append(check["id"])
            if len(calls) == 4:
                ready.set()
        assert release.wait(5)
        return {"ok": True}

    monkeypatch.setattr(app, "_run_healthcheck_probe", probe)
    with ThreadPoolExecutor(max_workers=4) as pool:
        monkeypatch.setattr(app, "HEALTHCHECK_POOL", pool)
        app.healthcheck_scan()
        try:
            assert ready.wait(3)
            app.healthcheck_scan()
            with pytest.raises(app.HealthcheckBusy):
                app.run_healthcheck_once(app.get_healthcheck(ids[0]))
            assert len(calls) == 4
        finally:
            release.set()
    assert sorted(calls) == ids and not app.HEALTHCHECK_RUNNING


def test_old_healthcheck_defaults_and_config(monkeypatch):
    cid = check_id()
    with app.db() as con:
        con.execute("DROP TRIGGER reset_changed_healthcheck")
        for col in ("failure_threshold", "recovery_threshold", "result_streak"):
            con.execute(f"ALTER TABLE healthchecks DROP COLUMN {col}")
    app.init_db()
    old = app.get_healthcheck(cid)
    assert old["failure_threshold"] == old["recovery_threshold"] == 1
    monkeypatch.setattr(app, "validate_outbound_url", lambda *args, **kw: None)
    app.import_config_data({"format": "debmirror-manager-config", "healthchecks": [
        {**old, "failure_threshold": 3, "recovery_threshold": 2}]}, replace_existing=True)
    assert app.get_healthcheck(cid)["failure_threshold"] == 3
    assert app.get_healthcheck(cid)["recovery_threshold"] == 2


@pytest.mark.parametrize("replace", [True, False])
def test_restore_file_failure_reverts_db_files_and_settings(monkeypatch, replace):
    mirrors(1)
    app.save_settings({"job_list_limit": 120})
    app.encrypt_secret("test")
    key = app.NOTIFICATION_SECRET_KEY_PATH.read_bytes()
    target = app.USER_SCRIPT_DIR / "test.sh"
    target.write_text("#!/bin/sh\nexit 0\n")
    backup = app.create_full_backup(backup_password="test-only-restore-password")
    with app.db() as con:
        con.execute("UPDATE mirrors SET name='newer'")
    app.save_settings({"job_list_limit": 180})
    target.write_text("changed")
    extra = app.USER_SCRIPT_DIR / "other"
    extra.write_text("keep")
    copy = app.shutil.copy2

    def fail(src, dst, **kwargs):
        if dst == target and "restore-tmp" in src.parts:
            raise OSError("test I/O failure")
        return copy(src, dst, **kwargs)

    monkeypatch.setattr(app.shutil, "copy2", fail)
    with pytest.raises(OSError, match="test I/O"):
        app.restore_full_backup_from_path(backup, replace=replace, backup_password="test-only-restore-password")
    assert app.get_mirror(1)["name"] == "newer"
    assert app.load_settings()["job_list_limit"] == 180
    assert target.read_text() == "changed" and extra.read_text() == "keep"
    assert app.NOTIFICATION_SECRET_KEY_PATH.read_bytes() == key
    assert not list(app.APP_DATA_DIR.glob("restore-recovery-*"))
    assert app._RESTORE_DB.get() is None and not app._RESTORING


def test_restore_gate_blocks_job_and_concurrent_request(client):
    with app.exclusive_restore():
        assert client.get("/login").status_code == 503
    assert client.get("/login").status_code in (200, 302)
    job()
    with pytest.raises(ValueError, match="Jobs"):
        with app.exclusive_restore():
            pytest.fail("active jobs must block a restore")
    assert not app._RESTORING
