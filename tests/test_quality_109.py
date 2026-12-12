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
