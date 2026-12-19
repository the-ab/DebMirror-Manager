# SPDX-License-Identifier: Apache-2.0
import io
import os
from pathlib import Path
import shutil
import subprocess
from unittest.mock import patch

import pytest

from app import main as app
from app.transfer_log import MirrorTransferLog, with_checksum_logging

PACKAGE = "pool/main/d/demo/demo_1.0+1_amd64.deb"


def test_replacement_and_interrupted_transfer_are_distinct():
    monitor = MirrorTransferLog(False)
    assert "Prüfsumme" in monitor.observe(f"[DMM-local] checksum {PACKAGE}\n")
    assert not monitor.observe("[ 17%] Getting: pool/new.deb... ok\n")
    assert not monitor.observe(f"[ 17%] Getting: {PACKAGE}.other... ok\n")
    assert "gestartet" in monitor.observe(f"[ 18%] Getting: {PACKAGE}... \t #** GET http://example.invalid\n")
    note = monitor.observe(f"[ 19%] Retrying: {PACKAGE}... \t #** GET http://user:secret@example.invalid\n")
    assert PACKAGE in note and "secret" not in note
    assert "abgeschlossen" in monitor.observe("ok\n")
    assert not monitor.observe("Cleanup mirror.\n")
    assert (monitor.local_checksums, monitor.started, monitor.completed, monitor.retries) == (1, 1, 1, 1)
    assert "Prüfsumme 1, Größe 0" in monitor.summary()


def test_size_is_not_a_checksum_error_and_download_failure_is_not_completion():
    monitor = MirrorTransferLog(False)
    assert "Dateigröße" in monitor.observe(f"[DMM-local] size {PACKAGE}")
    monitor.observe(f"Getting: {PACKAGE}... \n")
    monitor.observe(f"Download of {PACKAGE} failed: 404 Not Found\n")
    monitor.observe("ok\n")
    assert monitor.local_checksums == monitor.completed == 0
    assert monitor.sizes == monitor.started == 1


def test_checksum_message_with_followup_and_no_false_positive():
    monitor = MirrorTransferLog(False)
    path = "dists/stable/main/binary-amd64/Packages.gz"
    assert not monitor.observe("Verifying checksums.\n")
    assert not monitor.observe("Getting: pool/new.deb... ok\n")
    assert not monitor.summary()
    assert "Prüfsummenprüfung" in monitor.observe(f"{path} failed checksum verification, removing\n")
    assert "abgeschlossen" in monitor.observe(f"[100%] Getting: {path}... ok\n")
    assert monitor.started == monitor.completed == monitor.failures == 1
    assert not monitor.observe("Getting: " + path + "... ok\n")


def test_dry_run_never_claims_a_transfer():
    monitor = MirrorTransferLog(True)
    assert "Dry-Run" in monitor.observe(f"[DMM-local] checksum {PACKAGE}\n")
    assert not monitor.observe(f"Getting: {PACKAGE}... ok\n")
    assert not monitor.observe(f"Retrying: {PACKAGE}... ok\n")
    assert monitor.started == monitor.completed == monitor.retries == 0
    assert "Dry-Run" in monitor.summary()


def test_tracking_is_bounded():
    monitor = MirrorTransferLog(False)
    for i in range(1200):
        monitor.observe(f"[DMM-local] size pool/a{i}.deb")
    assert len(monitor.pending) == 1024
    assert monitor.sizes == 1200
    assert "begrenzt" in monitor.summary()


def test_checksum_diagnosis_keeps_gpg_and_success_priority():
    text = "dists/stable/Packages.gz failed checksum verification, removing"
    diagnosis = app.classify_job_error(text, 1)
    assert diagnosis["type"] == "checksum"
    assert all(app.translate_text(diagnosis[k], "en") != diagnosis[k] for k in ("title", "detail", "action"))
    assert app.classify_job_error("Hash Sum mismatch", 1)["type"] == "checksum"
    assert app.classify_job_error(text, 0)["type"] == ""
    assert app.classify_job_error(text + "\n[GNUPG:] BADSIG 12345678 Repo", 1)["type"] == "gpg-metadata-sync"
    assert app.classify_job_error(text + "\n404 Not Found", 1)["type"] == "dist"


def test_config_does_not_replace_defaults_or_auth(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    config = tmp_path / ".debmirror.conf"
    config.touch()
    plain = ["debmirror", "/mirror/demo"]
    assert with_checksum_logging(plain) == plain
    cmd = ["debmirror", "--checksums", "/mirror/demo"]
    actual = with_checksum_logging(cmd)
    assert f"--config-file={config}" in actual
    assert actual[-2].endswith("/debmirror-log.conf") and actual[-1] == cmd[-1]
    auth = ["debmirror", "--checksums", "--config-file=/tmp/test.conf", "/mirror/demo"]
    assert with_checksum_logging(auth) == [*auth[:-1], actual[-2], auth[-1]]


@pytest.mark.skipif(not shutil.which("perl"), reason="Perl is only required by debmirror")
def test_observer_preserves_check_result_and_skips_missing_files(tmp_path):
    package = tmp_path / PACKAGE
    package.parent.mkdir(parents=True)
    package.write_bytes(b"abc")
    conf = Path(app.__file__).with_name("debmirror-log.conf")
    result = subprocess.run(["perl", "-e", """
        our $verify_checksums = 1;
        our $calls = 0;
        sub check_file { ++$calls; return +{@_}->{matches}; }
        require $ARGV[0];
        die if check_file(filename => $ARGV[1], size => 3, matches => 0);
        die if check_file(filename => $ARGV[1], size => 4, matches => 0);
        die unless check_file(filename => $ARGV[1], size => 3, matches => 1);
        die if check_file(filename => 'pool/not-found', size => 3, matches => 0);
        die unless $calls == 4;
    """, str(conf), PACKAGE], cwd=tmp_path, check=True, text=True, capture_output=True)
    assert result.stdout.splitlines() == [f"[DMM-local] checksum {PACKAGE}", f"[DMM-local] size {PACKAGE}"]


@pytest.mark.parametrize("kind", ["mirror", "script"])
def test_stream_observes_mirror_only_and_keeps_raw_retry_input(tmp_path, monkeypatch, kind):
    monkeypatch.setattr(app, "DB_PATH", tmp_path / "db")
    app.init_db()
    with app.db() as con:
        jid = con.execute("""INSERT INTO jobs(mirror_name,job_type,status,started_at,log_path)
                           VALUES ('demo',?,'starting',?,'log')""", (kind, app.now_iso())).lastrowid
    original = f"[DMM-local] checksum {PACKAGE}\nGetting: {PACKAGE}... ok\nAll done.\n"
    log = io.StringIO()
    with patch.object(app.subprocess, "Popen") as start:
        start.return_value.pid = 123
        start.return_value.stdout = io.StringIO(original)
        start.return_value.wait.return_value = 0
        result = app.run_streamed_process_attempt(
            jid, ["debmirror", "--checksums", "/mirror/demo"], log, os.environ.copy(), 0o022, app.now_iso())
    assert result == (0, original)
    if kind == "mirror":
        assert "Erneuter Download abgeschlossen" in log.getvalue()
        assert "Prüfsumme 1" in log.getvalue()
        assert start.call_args.args[0][-2].endswith("/debmirror-log.conf")
    else:
        assert log.getvalue().split("\n", 1)[1] == original
        assert start.call_args.args[0] == ["debmirror", "--checksums", "/mirror/demo"]


def test_recheck_distinguishes_transfer_from_integrity_even_when_quiet():
    tracker = MirrorTransferLog(False)
    for reason in ("verified", "invalid", "unverified"):
        tracker.observe(f"[DMM-local] checksum {PACKAGE}")
        note = tracker.observe(f"[DMM-local] {reason} {PACKAGE}")
        assert ("WARNUNG" in note) == (reason != "verified")
        assert "Nachprüfung" in note and PACKAGE in note
    assert tracker.completed == 0 and not tracker.pending
    assert "bestanden 1, fehlgeschlagen 1, nicht möglich 1" in tracker.summary()
    dry = MirrorTransferLog(True)
    assert not dry.observe(f"[DMM-local] verified {PACKAGE}")
    assert not dry.summary()


@pytest.mark.skipif(not shutil.which("perl"), reason="Perl is only required by debmirror")
def test_only_successfully_replaced_packages_are_checked_again(tmp_path):
    package = tmp_path / PACKAGE
    package.parent.mkdir(parents=True)
    package.write_bytes(b"abc")
    conf = Path(app.__file__).with_name("debmirror-log.conf")
    result = subprocess.run(["perl", "-e", """
        our $verify_checksums = 1;
        our $do_dry_run = 0;
        our ($ok, $matches, $calls);
        sub check_file { ++$calls; die "unreadable" if $matches < 0; return $matches; }
        sub http_get { return $ok; }
        require $ARGV[0];
        $ok = 1;
        http_get($ARGV[1]);  # new package
        for my $mode (qw(good corrupt error failed dry)) {
            $do_dry_run = ($mode eq "dry");
            $ok = ($mode ne "failed");
            $matches = 0;
            check_file(filename => $ARGV[1], size => 3);
            $matches = $mode eq "error" ? -1 : ($mode eq "good");
            die unless http_get($ARGV[1]) == $ok;
        }
        die unless $calls == 8;
    """, str(conf), PACKAGE], cwd=tmp_path, check=True, text=True, capture_output=True)
    assert [line.split()[1] for line in result.stdout.splitlines()] == [
        "checksum", "verified", "checksum", "invalid", "checksum", "unverified", "checksum", "checksum"
    ]
