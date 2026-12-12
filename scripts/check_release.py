#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check a committed candidate in a temporary directory. Never publish or deploy."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PYTHON = sys.executable


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def export(ref, target):
    commit = git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
    package = target / "source.zip"
    git("archive", "--format=zip", "--prefix=debmirror-manager/", "-o", str(package), commit)
    with zipfile.ZipFile(package) as archive:
        archive.extractall(target)
    return commit, package, target / "debmirror-manager"


def check_upgrade(ref, work, package, digest, version, env):
    old, _, root = export(ref, work / "previous")
    data = work / "persistent"
    (data / "data").mkdir(parents=True)
    marker = data / "data" / "fixture"
    marker.write_text("unchanged")
    copies = {}
    for rel in (".env", "docker-compose/.env", "docker-compose/.env.no-nginx"):
        path = root / rel
        text = (root / (rel + ".example")).read_text()
        text += "\n# local test fixture\n"
        path.write_text(text)
        path.chmod(0o600)
        copies[path] = text
    updates = root / "updates"
    updates.mkdir(exist_ok=True)
    target = updates / f"debmirror-manager-v{version}.zip"
    shutil.copyfile(package, target)
    target.with_suffix(".zip.sha256").write_text(f"{digest}  {target.name}\n")
    subprocess.run(["bash", "update.sh", "--yes", "--no-build", "--file", str(target)],
                   check=True, cwd=root, stdout=subprocess.DEVNULL,
                   env={**env, "BASE_DATA": str(data), "UPDATE_DIR": "updates",
                        "UPDATE_BACKUP_DIR": "backup", "UPDATE_REQUIRE_CHECKSUM": "1"})
    if (root / "VERSION").read_text().strip() != version or marker.read_text() != "unchanged":
        raise RuntimeError("Version or persistent data mismatch")
    if not list((updates / "installed").glob("*.zip")) or not list((root / "backup").glob("*/VERSION")):
        raise RuntimeError("Missing installed package or backup")
    for path, before in copies.items():
        if before not in path.read_text() or path.stat().st_mode & 0o777 != 0o600:
            raise RuntimeError(f"Local settings changed in {path.name}")
    print("File upgrade passed from", old)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compose", action="store_true", help="Validate all three Compose variants")
    parser.add_argument("--upgrade-from", help="Exercise the file updater from a trusted previous tag or commit")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="debmirror-release-check-") as raw:
        work = Path(raw)
        env = {**os.environ, "TMPDIR": raw, "PYTHONDONTWRITEBYTECODE": "1"}
        commit, package, root = export("HEAD", work)
        version = (root / "VERSION").read_text().strip()
        digest = hashlib.sha256(package.read_bytes()).hexdigest()
        print("Checking", version, commit, "temporary ZIP SHA256", digest, flush=True)

        def run(*command):
            subprocess.run(command, cwd=root, check=True, env=env)

        run(PYTHON, "scripts/repository_audit.py")
        run(PYTHON, "-m", "compileall", "-q", "app", "tests", "scripts")
        for script in ("install.sh", "update.sh", "set-admin-password.sh"):
            run("bash", "-n", script)
        run(PYTHON, "-m", "pytest", "-q", "-p", "no:cacheprovider")
        if args.compose:
            shutil.copyfile(root / ".env.example", root / ".env")
            run("docker", "compose", "config", "--quiet")
            for suffix in ("", ".no-nginx"):
                run("docker", "compose", "--env-file", f"docker-compose/.env{suffix}.example",
                    "-f", f"docker-compose/compose{suffix}.yaml", "config", "--quiet")
            print("All three Compose variants passed")
        if args.upgrade_from:
            (work / "previous").mkdir()
            check_upgrade(args.upgrade_from, work, package, digest, version, env)


if __name__ == "__main__":
    main()
