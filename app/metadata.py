# SPDX-License-Identifier: Apache-2.0
"""Verify the selected APT indexes independently of debmirror's exit status."""
from __future__ import annotations

import hashlib
import io
import os
import re
import secrets
import stat
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import zip_longest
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
    bad_packages: int = 0
    missing_releases: set[str] = field(default_factory=set)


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
            elif len(parts) == 2 and parts[0] == "index":
                path = checked_path(parts[1])
                result.downloads.add(path)
            elif len(parts) == 2 and parts[0] == "missing-release":
                result.missing_releases.add(checked_path(parts[1]))
            elif parts == ["bad-package"]:
                result.bad_packages += 1
            else:
                raise MetadataError("Ungültige Metadatenliste des Mirror-Laufs.")
    return result


@contextmanager
def directory(parent, relative, *, optional=False):
    """Pin each directory. Never traverse repository-controlled symlinks."""
    fd = os.dup(parent)
    try:
        for part in relative.split("/") if relative else ():
            try:
                child = os.open(part, os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY, dir_fd=fd)
            except FileNotFoundError:
                if not optional:
                    raise
                yield None
                return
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


def same_release_content(plain: bytes, verified: bytes) -> bool:
    """Compare cleartext with gpgv output only after signature verification.

    OpenPGP cleartext signing strips trailing spaces and tabs (RFC 9580 §7).
    A final line ending may be added before the signature. Preserve blank
    lines, indentation and all other bytes. Never rewrite the signed files.
    """
    def lines(data):
        for line in io.BytesIO(data):
            yield line.removesuffix(b"\r\n").removesuffix(b"\n").rstrip(b" \t")

    return plain == verified or all(a == b for a, b in zip_longest(lines(plain), lines(verified)))


def read_release(fd, keyring: str, *, check_gpg: bool, allow_unsigned: bool) -> tuple[bytes, bool]:
    """Return the manifest bytes and whether their signature was verified."""
    with tempfile.TemporaryDirectory(prefix="dmm-release-") as tmp:
        work = Path(tmp)
        files = ("Release", "Release.gpg", "InRelease") if check_gpg else ("Release",)
        for name in files:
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
        if not check_gpg:
            if not plain.exists():
                raise MetadataError("Release-Datei für die Prüfsummenprüfung fehlt.")
            return plain.read_bytes(), False

        detached = (work / "Release.gpg").exists()
        if detached:
            if not plain.exists():
                raise MetadataError("Release zu Release.gpg fehlt.")
            verify("Release.gpg", "Release")
        if (work / "InRelease").exists():
            verify("--output", "verified", "InRelease")
            signed = (work / "verified").read_bytes()
            if plain.exists() and not same_release_content(plain.read_bytes(), signed):
                raise MetadataError("InRelease und Release stimmen nicht überein.")
            return signed, True
        if not detached and not (allow_unsigned and plain.exists()):
            raise MetadataError("Signierte Release-Datei fehlt.")
        return plain.read_bytes(), detached


def parse_release(data: bytes, *, suffix: str = ""):
    entries: dict[str, Entry] = {}
    fields = {}
    lengths = {"SHA256": 64, "SHA512": 128}
    section = ""
    for line in data.decode("utf-8").splitlines():
        if not line.strip():
            section = ""
        elif not line[0].isspace():
            key, _, value = line.partition(":")
            section = next((algo for algo in lengths if key == algo + suffix), "")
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
            if path in {"Release.gpg", "InRelease"} or (suffix and path == "Release"):
                raise MetadataError("Release verweist auf sich selbst.")
            entry = entries.setdefault(path, Entry(int(size)))
            if entry.size != int(size) or section in entry.hashes:
                raise MetadataError("Widersprüchliche Prüfsummenangaben in Release.")
            entry.hashes[section] = digest.lower()
    # Some archive generators include the input Release header in the
    # manifest. The top-level Release is the manifest, never a repair target.
    # Keep nested index files such as main/binary-amd64/Release.
    entries.pop("Release", None)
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


def check_metadata(target, requested, keyring, selection, fetch, report, check_stop, *,
                   staging=False, mirror_diffs=False, check_gpg=True,
                   allow_unsigned=False, allow_missing_release=False):
    """Check selected indexes and all locally published entries in the release manifest.

    On native failure check only the fetched staging files. Even an HTTP 200
    followed by an unpacking error may require a repair and a complete retry.
    """
    if not requested or set(requested) != set(selection.suites):
        raise MetadataError("Die Release-Dateien der angeforderten Distributionen sind unvollständig.")
    checked = repaired = failures = 0
    pending = set(selection.downloads)

    def verify_files(root, folder, prefix, dist, entries, required, by_hash):
        nonlocal checked, repaired, failures
        groups = {}
        for path in entries:
            parent, _, name = path.rpartition("/")
            groups.setdefault(parent, {})[name] = path
        for parent, paths in groups.items():
            check_stop()
            dirname = folder + ("/" + parent if parent else "")
            with directory(root, dirname, optional=True) as fd:
                if fd is None:
                    if required.intersection(paths.values()):
                        raise MetadataError(f"Metadatenverzeichnis fehlt · {prefix}{parent}")
                    continue
                present = set(os.listdir(fd))
                for name, path in paths.items():
                    if name not in present and path not in required:
                        continue  # Unselected architecture or format.
                    check_stop()
                    entry = entries[path]
                    checked += 1
                    if name in present:
                        with regular_file(fd, name) as f:
                            if matches(f, entry, check_stop):
                                continue
                    label = prefix + path
                    report(f"Metadaten fehlen oder weichen ab · {label}")
                    remote = f"dists/{dist}" + ("/" + parent if parent else "")
                    if by_hash and replace_from_hash(fd, name, entry, remote, fetch, check_stop):
                        repaired += 1
                        report(f"Über by-hash nachgeladen und geprüft · {label}")
                    else:
                        failures += 1
                        report(f"FEHLER · Keine passende by-hash-Datei · {label}")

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
            cache = ".temp/" + prefix[:-1]
            folder = cache if staging else prefix[:-1]
            # A local deletion after a successful download must not turn a
            # required check into an exception. Use this attempt's journal.
            if dist in selection.missing_releases:
                if not allow_missing_release:
                    raise MetadataError(f"{dist} · Release-Datei fehlt.")
                report(f"WARNUNG · {dist} · Release-Datei fehlt (--ignore-missing-release). "
                       "Keine Metadatenprüfung oder by-hash-Reparatur für diese Distribution.")
                continue
            with directory(root, folder) as suite:
                data, authenticated = read_release(suite, keyring, check_gpg=check_gpg,
                                                   allow_unsigned=allow_unsigned)
                fields, manifest = parse_release(data)
            aliases = {fields[k] for k in ("Suite", "Codename") if fields.get(k)}
            if aliases and not aliases.intersection({dist, local, dist.split("/")[0], local.split("/")[0]}):
                raise MetadataError("Release gehört nicht zur angeforderten Distribution.")
            if authenticated:
                report(f"{dist} · Release-Signatur geprüft.")
            else:
                reason = "GPG-Prüfung deaktiviert (--no-check-gpg)" if not check_gpg else (
                    "Release-Signatur fehlt (--ignore-release-gpg)")
                report(f"WARNUNG · {dist} · {reason}. Prüfe Größen und Prüfsummen ohne Herkunftsnachweis.")
            by_hash = fields.get("Acquire-By-Hash", "").lower() != "no"

            # Verify each PDiff patch via its parent Index.
            patches = {}
            for path in sorted(paths - manifest.keys()):
                parent, _, name = path.rpartition("/")
                if parent.endswith(".diff") and name.endswith(".gz") and parent + "/Index" in manifest:
                    patches.setdefault(parent, set()).add(name)
                    paths.remove(path)
                    paths.add(parent + "/Index")
                else:
                    label = "signierte Prüfsumme" if authenticated else "Prüfsumme"
                    raise MetadataError(f"Keine {label} für {prefix}{path}.")

            # debmirror keeps some downloads only in .temp (e.g. --diff=use).
            cached = set()
            if not staging:
                for path in paths:
                    if (path.endswith(".diff/Index") and not mirror_diffs) or (
                        path.endswith(("/Packages", "/Sources"))
                        and any(path + ext in manifest for ext in (".xz", ".gz"))
                    ):
                        cached.add(path)
            if cached:
                verify_files(root, cache, prefix, dist, {p: manifest[p] for p in cached}, cached, by_hash)
            entries = {p: manifest[p] for p in paths} if staging else manifest
            verify_files(root, folder, prefix, dist, entries, paths - cached, by_hash)

            for parent, names in patches.items():
                location = folder if mirror_diffs else cache
                with directory(root, f"{location}/{parent}") as fd, regular_file(fd, "Index") as index:
                    content = index.read(16 * 1024 * 1024 + 1)
                entry = manifest[parent + "/Index"]
                if len(content) != entry.size or any(hashlib.new(k.lower(), content).hexdigest() != h
                                                      for k, h in entry.hashes.items()):
                    raise MetadataError("Der PDiff-Index ist nicht vertrauenswürdig.")
                _, downloads = parse_release(content, suffix="-Download")
                if not names.issubset(downloads):
                    raise MetadataError("Prüfsumme für PDiff-Datei fehlt.")
                entries = {parent + "/" + name: downloads[name] for name in names}
                verify_files(root, location, prefix, dist, entries, set(entries), by_hash)
        if pending:
            raise MetadataError("Metadaten konnten keiner angeforderten Distribution zugeordnet werden.")
    finally:
        os.close(root)
    report(f"Metadaten geprüft {checked}, über by-hash repariert {repaired}, inkonsistent {failures}.")
    if failures:
        raise MetadataError(f"{failures} Metadatendatei(en) bleiben inkonsistent.")
    return repaired
