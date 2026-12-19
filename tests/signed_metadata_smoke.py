# SPDX-License-Identifier: Apache-2.0
"""Run inside the app image with --network=none and no production volumes."""
import gzip
import hashlib
import http.server
import os
import secrets
import subprocess
import tempfile
import threading
from email.utils import formatdate
from pathlib import Path
from unittest.mock import patch


def run_test():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        os.environ.update(APP_SECRET_KEY=secrets.token_hex(32), GNUPGHOME=str(base / "gnupg"))
        for var in ("APP_DATA_DIR", "APP_BACKUP_DIR", "APP_KEYRING_DIR", "APP_LOG_DIR", "MIRROR_BASE",
                    "IMPORT_SCRIPT_DIR", "USER_SCRIPT_DIR", "JOB_AUTH_CONFIG_DIR"):
            os.environ[var] = str(base / var)
        with patch("threading.Thread.start"):
            from app import main as app

        def cmd(*args):
            return subprocess.check_output(args, stderr=subprocess.PIPE)

        (base / "gnupg").mkdir(mode=0o700)
        cmd("gpg", "--batch", "--pinentry-mode", "loopback", "--passphrase", "",
            "--quick-generate-key", "Local Test <qa@example.invalid>", "ed25519", "sign", "1d")
        ring = app.APP_KEYRING_DIR / "test.gpg"
        ring.write_bytes(cmd("gpg", "--export"))
        dist = base / "deb/dists/stable"
        pkgdir = dist / "main/binary-amd64"
        pkgdir.mkdir(parents=True)
        pkg = "pool/main/d/demo/demo_1.0_amd64.deb"
        payload = b"fixture package data\n"
        (base / "deb" / pkg).parent.mkdir(parents=True)
        (base / "deb" / pkg).write_bytes(payload)
        control = ("Package: demo\nVersion: 1.0\nArchitecture: amd64\nDescription: Fixture\n"
                   f"Filename: {pkg}\nSize: {len(payload)}\n"
                   f"SHA256: {hashlib.sha256(payload).hexdigest()}\n\n")
        (pkgdir / "Packages").write_text(control)
        (pkgdir / "Release").write_text("Archive: stable\nComponent: main\nArchitecture: amd64\n")
        canonical = pkgdir / "Packages.gz"
        data = gzip.compress(control.encode())
        canonical.write_bytes(data)
        release = ("Origin: Demo\nLabel: Demo\nSuite: stable\nCodename: stable\n"
                   f"Date: {formatdate(usegmt=True)}\nArchitectures: amd64\nComponents: main\n"
                   "Acquire-By-Hash: yes\nDescription: Test\n")
        release += "SHA256:\n"
        for f in pkgdir.iterdir():
            body = f.read_bytes()
            release += f" {hashlib.sha256(body).hexdigest()} {len(body)} {f.relative_to(dist)}\n"
        def sign_release(text):
            (dist / "Release").write_text(text)
            for flag, name in (("--detach-sign", "Release.gpg"), ("--clearsign", "InRelease")):
                cmd("gpg", "--batch", "--yes", "--armor", flag, "-o", str(dist / name), str(dist / "Release"))

        sign_release(release)
        by_hash = pkgdir / "by-hash/SHA256" / hashlib.sha256(data).hexdigest()
        by_hash.parent.mkdir(parents=True)
        by_hash.write_bytes(data)
        requests = []

        class Handler(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *args):
                super().__init__(*args, directory=tmp)

            def log_message(self, *args):
                pass

            def do_GET(self):
                requests.append(self.path)
                super().do_GET()

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def run(case, expect, *, dry=False, tamper=False, package_error=False, options=""):
            target = app.MIRROR_BASE / case
            log = app.APP_LOG_DIR / (case + ".log")
            now = app.now_iso()
            with app.db() as con:
                mid = con.execute(
                    "INSERT INTO mirrors(name,method,host,root_path,target_path,dists,sections,archs,"
                    "keyring,rsync_extra,extra_options,diff_mode,source_mode,created_at,updated_at) "
                    "VALUES (?,'http',?,':deb/',?,'stable','main','amd64',?,'none','','none','nosource',?,?)",
                    (case, f"127.0.0.1:{server.server_port}", str(target), str(ring), now, now),
                ).lastrowid
                jid = con.execute(
                    "INSERT INTO jobs(mirror_id,mirror_name,job_type,status,dry_run,started_at,log_path) "
                    "VALUES (?,?,'mirror','starting',?,?,?)", (mid, case, dry, now, str(log))
                ).lastrowid
            if options:
                with app.db() as con:
                    con.execute("UPDATE mirrors SET extra_options=?, keyring=? WHERE id=?",
                                (options, "" if "--no-check-gpg" in options else str(ring), mid))
            if package_error:
                with app.db() as con:
                    con.execute("UPDATE mirrors SET extra_options='--checksums' WHERE id=?", (mid,))
                (target / pkg).parent.mkdir(parents=True)
                (target / pkg).write_bytes(b"x" * len(payload))
                (base / "deb" / pkg).write_bytes(b"z" * len(payload))
            argv = app.build_debmirror_command(app.get_mirror(mid), dry_run=dry)
            path = target / canonical.relative_to(base / "deb")
            native = app.run_streamed_process_attempt
            codes = []
            requests.clear()

            def process(*args):
                result = native(*args)
                codes.append(result[0])
                if tamper and not result[0]:
                    path.write_bytes(b"x" * len(data))
                return result

            with patch.object(app, "run_streamed_process_attempt", side_effect=process), \
                    patch.object(app, "notify_job_finished") as notify:
                app.run_job_thread(jid, argv, log, "test")
            with app.db() as con:
                row = con.execute("SELECT status,exit_code FROM jobs WHERE id=?", (jid,)).fetchone()
            text = log.read_text()
            hits = [x for x in requests if "/by-hash/" in x]
            print(case, codes, tuple(row), "by-hash", len(hits), flush=True)
            if row["status"] != expect:
                print(text[-1680:], flush=True)
            assert row["status"] == expect and (row["exit_code"] == 0) == (expect == "success")
            assert notify.call_args.args[1] == expect and notify.call_args.kwargs['dry_run'] == dry
            assert not list(target.rglob(".dmm-index-*"))
            if dry:
                assert not hits and not path.exists()
            elif expect == "success":
                assert "Metadaten geprüft" in text
                if "--ignore-missing-release" not in options:
                    assert path.read_bytes() == data
            return codes, hits, text, path

        try:
            header = b"Suite: stable\n"
            self_entry = f" {hashlib.sha256(header).hexdigest()} {len(header)} Release\n"
            for case, text in (
                ("docker", release.removesuffix("\n")),
                ("scpcom", release.replace("Components: main\n", "Components: main \n")),
                ("webmin", release + self_entry),
            ):
                sign_release(text)
                codes, hits, message, path = run(case, "success")
                assert codes == [0] and not hits and "Release-Signatur geprüft" in message
                assert (path.parents[2] / "Release").read_bytes() == text.encode()
                assert "Mirror-Zeitabgleich gestartet" in message
            sign_release(release)
            assert not run("clean", "success")[1]
            assert not run("dry", "success", dry=True)[1]
            assert len(run("final", "success", tamper=True)[1]) == 1
            by_hash.write_bytes(b"b" * len(data))
            codes, hits, message, path = run("unresolved", "error", tamper=True)
            assert codes == [0] and len(hits) == 1 and path.read_bytes() == b"x" * len(data)
            assert "Integritätsprüfung fehlgeschlagen" in message and "Mirror-Zeitabgleich gestartet" not in message
            by_hash.write_bytes(data)
            codes, hits, message, path = run("bad-package", "error", package_error=True)
            assert codes == [0] and not hits and "Ersatzpaket" in message
            (base / "deb" / pkg).write_bytes(payload)
            canonical.write_bytes(b"x" * len(data))
            codes, hits, message, path = run("staged", "success")
            assert len(codes) == 2 and codes[0] != 0 and codes[1] == 0 and len(hits) == 1
            by_hash.unlink()
            assert len(run("missing-hash", "error")[1]) == 1

            canonical.write_bytes(data)
            by_hash.write_bytes(data)
            allow = "--ignore-release-gpg"
            disabled = "--no-check-gpg"
            missing = "--ignore-missing-release"
            assert "Release-Signatur geprüft" in run("still-signed", "success", options=allow)[2]
            (dist / "Release.gpg").write_bytes(b"invalid signature")
            codes, hits, message, _ = run("bad-signature", "error", options=allow)
            assert codes == [0] and not hits and "Release-Signatur ungültig" in message
            (dist / "Release.gpg").unlink()
            (dist / "InRelease").unlink()
            for case, option in (("disabled", disabled), ("unsigned", allow)):
                codes, hits, message, _ = run(case, "success", options=option, tamper=True)
                assert codes == [0] and len(hits) == 1 and "ohne Herkunftsnachweis" in message
                assert "Release-Signatur geprüft" not in message and "Mirror-Zeitabgleich gestartet" in message
            by_hash.write_bytes(b"x" * len(data))
            codes, hits, message, _ = run("unsigned-corrupt", "error", options=disabled, tamper=True)
            assert codes == [0] and len(hits) == 1 and "inkonsistent" in message
            assert not run("strict-unsigned", "error")[1]
            assert not run("missing-flag-only", "error", options=missing)[1]

            (dist / "Release").unlink()
            # Without Release, debmirror requests binary-all as well.
            assert run("missing-index", "error", options=missing)[0][0] != 0
            all_dir = dist / "main/binary-all"
            all_dir.mkdir()
            (all_dir / "Packages.gz").write_bytes(gzip.compress(b""))
            codes, hits, message, _ = run("no-release", "success", options=missing)
            assert codes == [0] and not hits and "Release-Datei fehlt (--ignore-missing-release)" in message
            assert "Release-Signatur geprüft" not in message
            assert not run("unapproved-missing", "error", options=disabled)[1]
        finally:
            server.shutdown()
            server.server_close()
            cmd("gpgconf", "--kill", "gpg-agent")


if __name__ == "__main__":
    run_test()
