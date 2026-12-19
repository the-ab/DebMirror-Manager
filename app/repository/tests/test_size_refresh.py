# SPDX-License-Identifier: Apache-2.0
import subprocess
from unittest.mock import patch

import pytest

from app import main as app
from tests.conftest import authenticate, make_user


@pytest.fixture
def target(monkeypatch, tmp_path):
    for name in ("APP_DATA_DIR", "MIRROR_BASE", "USER_SCRIPT_DIR", "APP_LOG_DIR"):
        path = tmp_path / name
        path.mkdir()
        monkeypatch.setattr(app, name, path)
    for name in ("DB_PATH", "SETTINGS_PATH"):
        monkeypatch.setattr(app, name, tmp_path / name)
    monkeypatch.setattr(app, "ensure_job_worker_thread", lambda: None)
    monkeypatch.setattr(app, "SIZE_CALC_RUNNING", set())
    monkeypatch.setattr(app, "next_scheduled_job_time", lambda now: now)
    app.init_db()
    path = app.MIRROR_BASE / "demo"
    path.mkdir()
    (path / "index").write_text("one")
    script = app.USER_SCRIPT_DIR / "demo.sh"
    script.write_text("#!/bin/sh\nexit 1\n")
    script.chmod(0o700)
    app.set_user_script_target(script.name, str(path))
    mark(1)
    return str(path)


def mark(job):
    app.mark_pending_auto_size_calculation_after_job(
        job, "script", "demo.sh", {"source": "schedule:1"}, "success", app.now_iso()
    )


def test_success_drops_only_the_completed_path_even_outside_idle_window(target, monkeypatch):
    app.add_pending_auto_size_calculation(
        target_type="mirror", target_id="2", target_name="other", path_value=target + "-other",
        job_id=2, finished_at=app.now_iso(), source="schedule:1",
    )
    app._size_worker(target)
    assert app._size_cache_row(target)["status"] == "ok"
    state = app.size_calculation_queue_state()
    assert state["pending_count"] == state["total_waiting"] == 1
    assert [item["job_id"] for item in state["pending_items"]] == [2]
    monkeypatch.setattr(app, "next_scheduled_job_time", lambda now: None)
    with patch.object(app, "request_size_calculation", return_value=False) as request:
        app.auto_size_recalculation_scan()
    request.assert_called_once_with(target + "-other", force=True, queue_when_blocked=False)


def test_same_second_update_during_measurement_is_preserved(target, monkeypatch):
    clock = app.now_iso()
    monkeypatch.setattr(app, "now_iso", lambda: clock)
    measure = app.direct_path_size_info

    def overlap(path, timeout):
        result = measure(path, timeout)
        mark(2)
        return result

    with patch.object(app, "direct_path_size_info", side_effect=overlap):
        app._size_worker(target)
    assert [item["job_id"] for item in app.pending_auto_size_calculations()] == [2]
    monkeypatch.setattr(app, "next_scheduled_job_time", lambda now: None)
    with patch.object(app, "request_size_calculation", return_value=False) as request:
        app.auto_size_recalculation_scan()
    request.assert_called_once_with(target, force=True, queue_when_blocked=False)
    app._size_worker(target)
    assert app.size_calculation_queue_state()["total_waiting"] == 0


@pytest.mark.parametrize("outcome", ["error", "timeout", "missing", "queued"])
def test_failed_or_deferred_measurement_is_not_a_completed_refresh(target, outcome, monkeypatch):
    if outcome == "queued":
        with patch.object(app, "queued_or_active_jobs_count", return_value=1):
            app._size_worker(target)
    elif outcome == "missing":
        (app.MIRROR_BASE / "demo").rename(app.MIRROR_BASE / "moved")
        app._size_worker(target)
    else:
        exc = subprocess.TimeoutExpired("du", 1) if outcome == "timeout" else OSError("du")
        with patch.object(app, "direct_path_size_info", side_effect=exc):
            app._size_worker(target)
    assert app._size_cache_row(target)["status"] == outcome
    assert app.size_calculation_queue_state()["pending_count"] == 1
    monkeypatch.setattr(app, "next_scheduled_job_time", lambda now: None)
    with patch.object(app, "request_size_calculation", return_value=False) as request:
        app.auto_size_recalculation_scan()
    request.assert_called_once_with(target, force=True, queue_when_blocked=False)


@pytest.mark.parametrize("origin", ["/", "/user-scripts"])
@pytest.mark.parametrize("blocked", [True, False])
def test_refresh_returns_to_form_and_clears_only_on_completion(client, target, origin, blocked):
    csrf = authenticate(client, make_user("operator"))
    page = client.get(origin)
    assert page.status_code == 200
    assert (b'name="return_to" value="dashboard"' in page.data) == (origin == "/")
    data = {"action": "recalculate_size", "script_name": "demo.sh", "_csrf_token": csrf}
    if origin == "/":
        data["return_to"] = "dashboard"
    with patch.object(app, "queued_or_active_jobs_count", return_value=int(blocked)), \
         patch.object(app.threading.Thread, "start") as start, patch.object(app, "start_script_job") as script:
        response = client.post("/user-scripts", data=data)
        assert response.status_code == 302 and response.location == origin
        with client.session_transaction() as session:
            assert session["_flashes"][-1][0] == ("info" if blocked else "success")
        assert app.size_calculation_queue_state()["pending_count"] == 1
        client.post("/user-scripts", data=data)
        if blocked:
            start.assert_not_called()
            assert app.size_calculation_queue_state()["queued_count"] == 1
        else:
            start.assert_called_once()
        script.assert_not_called()
    if blocked:
        with patch.object(app.threading.Thread, "start") as start:
            app.process_queued_size_calculations()
            start.assert_called_once()
    app._size_worker(target)
    assert app.size_calculation_queue_state()["total_waiting"] == 0
    assert app._size_cache_row(target)["status"] == "ok"


def test_invalid_return_target_and_external_referrer_are_ignored(client, target):
    csrf = authenticate(client, make_user("operator"))
    data = {"action": "recalculate_size", "script_name": "demo.sh", "_csrf_token": csrf,
            "return_to": "//example.invalid"}
    with patch.object(app, "request_size_calculation", return_value=True) as request:
        response = client.post("/user-scripts", data=data, headers={"Referer": "https://example.invalid"})
        assert response.location == "/user-scripts"
        request.assert_called_once_with(target, force=True)
    data.update(script_name="missing.sh", return_to="dashboard")
    assert client.post("/user-scripts", data=data).location == "/"


def test_cache_write_failure_keeps_the_marker(target):
    with patch.object(app, "_write_size_cache", return_value=False):
        app._size_worker(target)
    assert app.size_calculation_queue_state()["pending_count"] == 1


def test_dashboard_worker_completes_without_starting_script(client, target):
    csrf = authenticate(client, make_user("operator"))
    data = {"action": "recalculate_size", "script_name": "demo.sh",
            "_csrf_token": csrf, "return_to": "dashboard"}
    workers = []
    start = app.threading.Thread.start

    def track(thread):
        workers.append(thread)
        start(thread)

    with patch.object(app.threading.Thread, "start", track), patch.object(app, "start_script_job") as script:
        response = client.post("/user-scripts", data=data, follow_redirects=True)
        for thread in workers:
            thread.join(10)
        assert response.status_code == 200 and response.request.path == "/"
        script.assert_not_called()
    assert len(workers) == 1 and not workers[0].is_alive()
    assert app._size_cache_row(target)["bytes"] > 0
    state = app.size_calculation_queue_state()
    assert state["running_count"] == state["total_waiting"] == 0
    with patch.object(app, "next_scheduled_job_time", return_value=None), \
         patch.object(app, "request_size_calculation") as request:
        app.auto_size_recalculation_scan()
        request.assert_not_called()
