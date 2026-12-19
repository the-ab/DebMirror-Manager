# SPDX-License-Identifier: Apache-2.0
import datetime as dt
import io
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from app import main as app
from tests.conftest import authenticate, make_user


@pytest.fixture
def clock(monkeypatch, tmp_path):
    for name in ("APP_DATA_DIR", "MIRROR_BASE", "APP_LOG_DIR", "APP_KEYRING_DIR", "APP_BACKUP_DIR",
                 "USER_SCRIPT_DIR", "IMPORT_SCRIPT_DIR"):
        path = tmp_path / name
        path.mkdir()
        monkeypatch.setattr(app, name, path)
    for name in ("DB_PATH", "SETTINGS_PATH"):
        monkeypatch.setattr(app, name, tmp_path / name)
    monkeypatch.setattr(app, "ensure_job_worker_thread", lambda: None)
    monkeypatch.setattr(app, "notify_job_finished", lambda *a, **k: None)
    monkeypatch.setattr(app, "mirror_storage_guard_info", lambda: {"blocked": False})
    monkeypatch.setattr(app, "max_parallel_jobs", lambda: 1)
    monkeypatch.setattr(app, "runtime_dependency_checks", lambda: [])
    monkeypatch.setattr(app, "build_debmirror_command", lambda *a, **k: ["/bin/true"])
    start = dt.datetime(2026, 12, 19, 2)
    minute = [0]
    monkeypatch.setattr(app, "local_now", lambda: start + dt.timedelta(minutes=minute[0]))
    app.init_db()
    with app.db() as con:
        con.execute("""INSERT INTO job_schedules(name,times,created_at,updated_at)
                       VALUES ('Pair','02:00',?,?)""", (app.now_iso(), app.now_iso()))
        for name in ("alpha", "beta"):
            target = app.MIRROR_BASE / name
            target.mkdir()
            con.execute("""INSERT INTO mirrors(name,method,host,target_path,dists,sections,archs,created_at,updated_at)
                VALUES (?, 'https','example.invalid', ?, 'stable','main','amd64',?,?)""",
                        (name, str(target), app.now_iso(), app.now_iso()))
            path = app.USER_SCRIPT_DIR / (name + ".sh")
            path.write_text("#!/bin/sh\nexit 0\n")
            path.chmod(0o700)
            app.set_user_script_enabled(path.name, True)
    return minute


def job(jid):
    with app.db() as con:
        record = con.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone()
    return app.enrich_job_duration(dict(record))


def claim(jid):
    assert [r["id"] for r in app.next_queued_jobs()] == [jid]
    with app.db() as con:
        con.execute("UPDATE jobs SET status='starting' WHERE id=? AND status='queued'", (jid,))
    assert not app.next_queued_jobs()
    return job(jid)


@pytest.mark.parametrize("kind", ["mirror", "script"])
def test_serial_schedule_reports_execution_and_wait_separately(clock, kind, client):
    schedule = dict(id=1, name="Pair", job_kind=kind, script_selection="all", dry_run=1, schedule_type="daily")
    assert app.dispatch_schedule(schedule, "2026-12-19 02:00")
    assert job(1)["queued_at"] == job(2)["queued_at"] == "2026-12-19 02:00:00"
    assert job(2)["started_at"] == "" and job(2)["duration_h"] == "-"
    for jid, begin, end in [(1, 0, 10), (2, 10, 13)]:
        item = claim(jid)
        assert not item["started_at"] and item["duration_h"] == "-"

        def finish():
            assert job(jid)["status"] == "running"
            clock[0] = begin + 1
            assert job(jid)["duration_h"] == "1m 0s bisher"
            assert not app.next_queued_jobs()
            clock[0] = end
            return 0

        with patch.object(app.subprocess, "Popen") as launch:
            launch.return_value.pid = 1234
            launch.return_value.stdout = io.StringIO("")
            launch.return_value.wait.side_effect = finish
            app.run_job_thread(jid, json.loads(item["command_json"]), Path(item["log_path"]), item["source"])
        assert job(jid)["status"] == "success"
    second = job(2)
    assert job(1)["duration_h"] == "10m 0s"
    assert second["started_at"] == "2026-12-19 02:10:00"
    assert second["wait_h"] == "10m 0s" and second["duration_h"] == "3m 0s"
    log = Path(second["log_path"]).read_text()
    assert "[2026-12-19 02:10:00] Status: running" in log and "Dauer=3m 0s" in log
    authenticate(client, make_user("operator"))
    for url in ("/", "/jobs", "/jobs/2"):
        page = client.get(url).get_data(as_text=True)
        assert second["started_at"] in page and "3m 0s" in page and "13m 0s" not in page
    assert "Wait time" in page and "10m 0s" in page
    stream = client.get("/jobs/2/stream").get_data(as_text=True)
    for event in ("status", "done"):
        data = json.loads(stream.split(f"event: {event}\ndata: ")[1].splitlines()[0])
        assert data["started_at"] == second["started_at"] and data["duration_h"] == "3m 0s"
        assert data["wait_h"] == "10m 0s"


@pytest.mark.parametrize("kind", ["mirror", "script", "time_sync"])
def test_stop_before_start_has_only_wait_time(clock, kind):
    jid = {"mirror": lambda: app.start_job(1, dry_run=True),
           "script": lambda: app.start_script_job("alpha.sh"),
           "time_sync": lambda: app.start_mirror_time_sync_job(1)}[kind]()
    clock[0] = 4
    assert job(jid)["wait_h"] == "4m 0s"
    app.stop_job(jid)
    clock[0] = 8
    item = job(jid)
    assert item["status"] == "stopped" and not item["started_at"]
    assert item["duration_h"] == "-" and item["wait_h"] == "4m 0s"


def test_failed_spawn_has_no_runtime(clock):
    jid = app.start_script_job("alpha.sh")
    row = claim(jid)
    clock[0] = 7
    path = Path(row["log_path"])
    app.run_job_thread(jid, [str(app.MIRROR_BASE / "absent")], path, "manual")
    assert job(jid)["status"] == "error" and job(jid)["duration_h"] == "-"
    assert "Status: running" not in path.read_text() and "Dauer=-" in path.read_text()


def test_retry_retains_first_start_and_legacy_interval(clock):
    jid = app.start_job(1)
    claim(jid)
    output = io.StringIO()
    for minute in (10, 12):
        clock[0] = minute
        assert app.run_streamed_process_attempt(jid, ["/bin/true"], output, os.environ.copy(),
                                                0o077, app.now_iso())[0] == 0
    assert output.getvalue().count("Status: running") == 1
    assert job(jid)["started_at"] == "2026-12-19 02:10:00"
    assert job(jid)["duration_h"] == "2m 0s bisher"
    mirror = dict(id=1, enabled=1, schedule_mode="interval", interval_hours=1)
    assert app.next_due_for_legacy_profile(mirror, app.local_now()) == dt.datetime(2026, 12, 19, 3)


def test_upgrade_only_migrates_pending_jobs(clock):
    with app.db() as con:
        con.execute("ALTER TABLE jobs DROP COLUMN queued_at")
        for status in ("queued", "starting", "success"):
            con.execute("INSERT INTO jobs(mirror_name, status, log_path, started_at) VALUES ('old',?,'',?)",
                        (status, app.now_iso()))
    first = app.now_iso()
    clock[0] = 10
    app.init_db()
    app.init_db()
    for jid in (1, 2):
        assert job(jid)["queued_at"] == first and not job(jid)["started_at"]
    assert job(3)["started_at"] == first and not job(3)["queued_at"]
