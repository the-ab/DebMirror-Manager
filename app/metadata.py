# SPDX-License-Identifier: Apache-2.0
"""Verify the selected APT indexes independently of debmirror's exit status."""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path


class MetadataError(RuntimeError):
    """Only log messages safe to display, never transport or GPG diagnostics."""


@dataclass
class Entry:
    size: int
    hashes: dict[str, str] = field(default_factory=dict)


@dataclass
class Selection:
    # Requested suite -> physical directory (debmirror may use the codename).
    suites: dict[str, str] = field(default_factory=dict)
    downloads: set[str] = field(default_factory=set)
    failed: set[str] = field(default_factory=set)
    bad_packages: int = 0


def checked_path(value: str) -> str:
    if (not re.fullmatch(r"[a-zA-Z0-9._+/@~%:=-]{1,2048}", value)
            or any(part in {"", ".", ".."} for part in value.split("/"))):
        raise MetadataError("Ungültiger Metadatenpfad.")
    return value


def read_selection(journal: Path) -> Selection:
    """Read the private per-attempt journal, never infer paths from console text."""
    result = Selection()
    with journal.open(encoding="utf-8") as entries:
        for line in entries:
            parts = line.rstrip("\n").split("\t")
            if len(parts) == 3 and parts[0] == "suite":
                result.suites[checked_path(parts[1])] = checked_path(parts[2])
            elif len(parts) == 2 and parts[0] in ("ok", "failed"):
                path = checked_path(parts[1])
                result.downloads.add(path)
                if parts[0] == "failed":
                    result.failed.add(path)
                else:
                    result.failed.discard(path)
            elif parts == ["bad-package"]:
                result.bad_packages += 1
            else:
                raise MetadataError("Ungültige Metadatenliste des Mirror-Laufs.")
    return result


@contextmanager
def directory(parent, relative):
    """Pin each directory. Never traverse repository-controlled symlinks."""
    fd = os.dup(parent)
    try:
        for part in relative.split("/") if relative else ():
            child = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def regular_file(fd, name):
    info = os.stat(name, dir_fd=fd, follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode):
        raise MetadataError("Unzulässiger Dateityp im Metadatenverzeichnis.")
    return os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), "rb")


def verified_release(fd, keyring: str) -> bytes:
    """Authenticate the exact bytes parsed below, also checking both forms if present."""
    with tempfile.TemporaryDirectory(prefix="dmm-release-") as tmp:
        work = Path(tmp)
        for name in ("Release", "Release.gpg", "InRelease"):
            try:
                with regular_file(fd, name) as f:
                    data = f.read(16 * 1024 * 1024 + 1)
            except FileNotFoundError:
                continue
            if len(data) > 16 * 1024 * 1024:
                raise MetadataError("Release-Datei überschreitet das Größenlimit.")
            (work / name).write_bytes(data)

        def verify(*args):
            cmd = ["gpgv", "--status-fd", "1"]
            if keyring:
                cmd.extend(["--keyring", keyring])
            proc = subprocess.run([*cmd, *args], cwd=work, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=30)
            status = set(re.findall(rb"^\[GNUPG:\] (\w+)", proc.stdout, re.M))
            # Multi-signed archives can include additional, unknown signing keys.
            unknown = proc.returncode == 2 and b"NO_PUBKEY" in status
            if (b"VALIDSIG" not in status or (proc.returncode and not unknown)
                    or status & {b"BADSIG", b"EXPSIG", b"EXPKEYSIG", b"REVKEYSIG", b"NODATA", b"FAILURE"}):
                raise MetadataError("Release-Signatur ungültig oder Schlüssel nicht vertrauenswürdig.")

        plain = work / "Release"
        detached = (work / "Release.gpg").exists()
        if detached:
            if not plain.exists():
                raise MetadataError("Release zu Release.gpg fehlt.")
            verify("Release.gpg", "Release")
        if (work / "InRelease").exists():
            verify("--output", "verified", "InRelease")
            signed = (work / "verified").read_bytes()
            if plain.exists() and plain.read_bytes().replace(b"\r\n", b"\n") != signed.replace(b"\r\n", b"\n"):
                raise MetadataError("InRelease und Release stimmen nicht überein.")
            return signed
        if not detached:
            raise MetadataError("Signierte Release-Datei fehlt.")
        return plain.read_bytes()


def parse_release(data: bytes):
    entries: dict[str, Entry] = {}
    fields = {}
    lengths = {"SHA256": 64, "SHA512": 128}
    section = ""
    for line in data.decode("utf-8").splitlines():
        if not line.strip():
            section = ""
        elif not line[0].isspace():
            key, _, value = line.partition(":")
            section = key if key in lengths else ""
            if key in {"Codename", "Suite", "Acquire-By-Hash"}:
                if key in fields:
                    raise MetadataError("Doppeltes Feld in Release.")
                fields[key] = value.strip()
        elif section:
            words = line.split()
            if (len(words) != 3 or not re.fullmatch(r"[a-fA-F0-9]+", words[0])
                    or len(words[0]) != lengths[section] or not re.fullmatch(r"\d{1,18}", words[1])):
                raise MetadataError("Ungültige Prüfsummenzeile in Release.")
            digest, size, name = words
            path = checked_path(name.removeprefix("./"))
            if path in {"Release", "Release.gpg", "InRelease"}:
                raise MetadataError("Release verweist auf sich selbst.")
            entry = entries.setdefault(path, Entry(int(size)))
            if entry.size != int(size) or section in entry.hashes:
                raise MetadataError("Widersprüchliche Prüfsummenangaben in Release.")
            entry.hashes[section] = digest.lower()
    if not entries:
        raise MetadataError("Keine SHA256- oder SHA512-Prüfsummen in Release.")
    return fields, entries


def matches(f, entry, check_stop):
    if os.fstat(f.fileno()).st_size != entry.size:
        return False
    hashes = {key: hashlib.new(key.lower()) for key in entry.hashes}
    f.seek(0)
    while chunk := f.read(1024 * 1024):
        check_stop()
        for h in hashes.values():
            h.update(chunk)
    return all(h.hexdigest() == entry.hashes[key] for key, h in hashes.items())


def replace_from_hash(fd, filename, entry, upstream_dir, fetch, check_stop):
    """Receive into a new inode on the destination filesystem, never overwrite in place."""
    for algo in ("SHA512", "SHA256"):
        if algo not in entry.hashes:
            continue
        check_stop()
        temp = ".dmm-index-" + secrets.token_hex(16)
        raw = os.open(temp, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
        try:
            with os.fdopen(raw, "w+b") as output:
                remote = f"{upstream_dir}/by-hash/{algo}/{entry.hashes[algo]}"
                if not fetch(remote, output, entry.size, check_stop):
                    continue
                output.flush()
                if not matches(output, entry, check_stop):
                    continue
                os.fchmod(raw, 0o644)
                os.fsync(raw)
                check_stop()
                os.replace(temp, filename, src_dir_fd=fd, dst_dir_fd=fd)
                return True
        finally:
            try:
                os.unlink(temp, dir_fd=fd)
            except FileNotFoundError:
                pass
    return False


def check_metadata(target, requested, keyring, selection, fetch, report, check_stop, *, staging=False):
    """Check all mirrored entries, including reused indexes and vanished downloads.

    An aborted transfer can leave a signed staging area and no published index.
    Only repair explicitly failed paths there, then let debmirror run again.
    """
    if set(requested) != set(selection.suites):
        raise MetadataError("Die Release-Dateien der angeforderten Distributionen sind unvollständig.")
    checked = repaired = failures = 0
    selected = selection.failed if staging else selection.downloads
    pending = set(selected)
    root = os.open(target, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        # Process nested suites before parents with a shared path prefix.
        for dist, local in sorted(selection.suites.items(), key=lambda pair: -len(pair[1])):
            check_stop()
            prefix = "dists/" + checked_path(local) + "/"
            paths = {p[len(prefix):] for p in pending if p.startswith(prefix)}
            pending.difference_update(prefix + p for p in paths)
            if staging and not paths:
                continue
            folder = (".temp/" if staging else "") + prefix[:-1]
            with directory(root, folder) as suite:
                fields, manifest = parse_release(verified_release(suite, keyring))
                aliases = {fields[k] for k in ("Suite", "Codename") if fields.get(k)}
                if aliases and not aliases.intersection({dist, local, dist.split("/")[0], local.split("/")[0]}):
                    raise MetadataError("Release gehört nicht zur angeforderten Distribution.")
                for path in sorted(paths - manifest.keys()):
                    # Individual pdiff patches are covered by the signed .diff/Index.
                    if ".diff/" not in path or path.endswith(".diff/Index"):
                        raise MetadataError(f"Keine signierte Prüfsumme für {prefix}{path}.")
                report(f"{dist} · Release-Signatur geprüft.")
                for path in sorted(paths if staging else manifest):
                    check_stop()
                    entry = manifest.get(path)
                    if entry is None:
                        continue
                    parent, _, name = path.rpartition("/")
                    try:
                        with directory(suite, parent) as fd:
                            try:
                                with regular_file(fd, name) as f:
                                    ok = matches(f, entry, check_stop)
                            except FileNotFoundError:
                                if path not in paths:
                                    continue  # Unselected architecture or format.
                                ok = False
                            checked += 1
                            if ok:
                                continue
                            label = prefix + path
                            report(f"Metadaten fehlen oder weichen ab · {label}")
                            remote = f"dists/{dist}" + ("/" + parent if parent else "")
                            if (fields.get("Acquire-By-Hash", "").lower() != "no"
                                    and replace_from_hash(fd, name, entry, remote, fetch, check_stop)):
                                repaired += 1
                                report(f"Über by-hash nachgeladen und geprüft · {label}")
                            else:
                                failures += 1
                                report(f"FEHLER · Keine passende by-hash-Datei · {label}")
                    except FileNotFoundError:
                        if path in paths:
                            failures += 1
                            report(f"FEHLER · Metadatenverzeichnis fehlt · {prefix}{path}")
        if pending:
            raise MetadataError("Metadaten konnten keiner signierten Distribution zugeordnet werden.")
    finally:
        os.close(root)
    report(f"Metadaten geprüft {checked}, über by-hash repariert {repaired}, inkonsistent {failures}.")
    if failures:
        raise MetadataError(f"{failures} Metadatendatei(en) bleiben inkonsistent.")
    return repaired
