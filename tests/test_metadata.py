# SPDX-License-Identifier: Apache-2.0
import hashlib
from pathlib import Path
import shutil
import subprocess
from unittest.mock import patch

import pytest

from app import metadata as meta

INDEX = "main/binary-amd64/Packages.xz"
DATA = b"good-index"
HASH = hashlib.sha256(DATA).hexdigest()


def release(items, field="yes"):
    lines = ["Suite: stable", "Codename: demo", f"Acquire-By-Hash: {field}", "SHA256:"]
    for name, body in items.items():
        lines.append(f" {hashlib.sha256(body).hexdigest()} {len(body)} {name}")
    return ("\n".join(lines) + "\n").encode()


@pytest.fixture(scope="module")
def signing(tmp_path_factory):
    if not shutil.which("gpg") or not shutil.which("gpgv"):
        pytest.skip("Signing integration needs GnuPG")
    root = tmp_path_factory.mktemp("signing")
    home = root / "gnupg"
    home.mkdir(mode=0o700)

    def gpg(*args):
        return subprocess.check_output(["gpg", "--homedir", str(home), "--batch", "--yes", "--pinentry-mode",
                                        "loopback", "--passphrase", "", *args], stderr=subprocess.PIPE)

    gpg("--quick-generate-key", "Local Test <test@example.invalid>", "ed25519", "sign", "1d")
    ring = root / "test.gpg"
    ring.write_bytes(gpg("--export"))

    def sign(folder, contents, forms=("Release.gpg", "InRelease")):
        folder.mkdir(parents=True, exist_ok=True)
        plain = folder / "Release"
        plain.write_bytes(contents)
        for name in forms:
            gpg("--armor", "--detach-sign" if name.endswith(".gpg") else "--clearsign",
                "--output", str(folder / name), str(plain))
        return str(ring)

    yield sign
    subprocess.run(["gpgconf", "--homedir", str(home), "--kill", "gpg-agent"], check=False)


def check(root, key, *, need=(), bad=(), response=DATA, staging=False, stop=lambda: None):
    called = []

    def fetch(path, out, size, check_stop):
        called.append(path)
        if response is None:
            return False
        out.write(response)
        return True

    selection = meta.Selection({"stable": "demo"}, {"dists/demo/" + x for x in need},
                               {"dists/demo/" + x for x in bad})
    result = meta.check_metadata(root, ["stable"], key, selection, fetch, lambda line: None, stop,
                                 staging=staging)
    return result, called


@pytest.mark.parametrize("forms", [("Release.gpg",), ("InRelease",), ("InRelease", "Release.gpg")])
def test_signed_repair_includes_preexisting_file_and_skips_unselected(tmp_path, signing, forms):
    dist = tmp_path / "dists/demo"
    key = signing(dist, release({INDEX: DATA, "main/binary-arm64/Packages": b"unused"}), forms)
    path = dist / INDEX
    path.parent.mkdir(parents=True)
    path.write_bytes(b"x" * len(DATA))
    old = tmp_path / "old"
    old.hardlink_to(path)
    assert check(tmp_path, key) == (1, [f"dists/stable/main/binary-amd64/by-hash/SHA256/{HASH}"])
    assert old.read_bytes() != DATA and path.read_bytes() == DATA
    assert path.stat().st_mode & 0o777 == 0o644
    assert check(tmp_path, key) == (0, [])


def test_all_index_types_and_disappeared_download(tmp_path, signing):
    names = [INDEX, "main/source/Sources.gz", "main/binary-amd64/Release", "main/i18n/Translation-de.xz",
             "main/dep11/Components-amd64.yml.gz", "main/Contents-amd64.gz", "main/cnf/Commands-amd64.xz"]
    dist = tmp_path / "dists/demo"
    key = signing(dist, release(dict.fromkeys(names, DATA)))
    for n in names:
        (dist / n).parent.mkdir(exist_ok=True, parents=True)
    assert check(tmp_path, key, need=names)[0] == len(names)
    assert all((dist / n).read_bytes() == DATA for n in names)


@pytest.mark.parametrize("replacement", [None, b"x" * len(DATA), b"short", DATA + b"x"])
def test_failed_repair_never_publishes_invalid_bytes(tmp_path, signing, replacement):
    dist = tmp_path / "dists/demo"
    key = signing(dist, release({INDEX: DATA}))
    path = dist / INDEX
    path.parent.mkdir(parents=True)
    path.write_bytes(b"old")
    with pytest.raises(meta.MetadataError, match="inkonsistent"):
        check(tmp_path, key, response=replacement)
    assert path.read_bytes() == b"old" and list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("tamper", ["Release", "InRelease", "Release.gpg", "unsigned", "wrong-key"])
def test_untrusted_release_cannot_trigger_fetch(tmp_path, signing, tamper):
    dist = tmp_path / "dists/demo"
    key = signing(dist, release({INDEX: DATA}), () if tamper == "unsigned" else ("Release.gpg", "InRelease"))
    if tamper == "wrong-key":
        key = str(tmp_path / "unknown.gpg")
    elif tamper != "unsigned":
        (dist / tamper).write_bytes(b"changed")
    with patch.object(meta, "replace_from_hash") as fetch, pytest.raises(meta.MetadataError):
        check(tmp_path, key, need=[INDEX])
    fetch.assert_not_called()


def test_inline_signature_does_not_authenticate_another_plain_release(tmp_path, signing):
    dist = tmp_path / "dists/demo"
    key = signing(dist, release({INDEX: DATA}), ("InRelease",))
    (dist / "Release").write_bytes(release({INDEX: b"bad"}))
    with pytest.raises(meta.MetadataError, match="stimmen nicht"):
        check(tmp_path, key)


@pytest.mark.parametrize("invalid", [
    b"MD5Sum:\n d41d8cd98f00b204e9800998ecf8427e 0 index\n",
    release({"../../other": DATA}), release({"/abs": DATA}), release({"dir/../other": DATA}),
    release({INDEX: DATA}) + f" {HASH} 10 {INDEX}\n".encode(),
    release({INDEX: DATA}) + f"SHA512:\n {'0'*128} 20 {INDEX}\n".encode(),
])
def test_unsafe_weak_or_conflicting_manifest_rejected(invalid):
    with pytest.raises(meta.MetadataError):
        meta.parse_release(invalid)


def test_symlink_never_followed(tmp_path, signing):
    dist = tmp_path / "dists/demo"
    key = signing(dist, release({INDEX: DATA}))
    out = tmp_path / "outside"
    out.mkdir()
    (dist / "main").symlink_to(out)
    with pytest.raises((meta.MetadataError, OSError)):
        check(tmp_path, key, need=[INDEX])
    assert not list(out.iterdir())


def test_retry_repairs_only_failed_staged_indexes(tmp_path, signing):
    dist = tmp_path / ".temp/dists/demo"
    key = signing(dist, release({INDEX: DATA, "other": DATA}))
    (dist / INDEX).parent.mkdir(parents=True)
    (dist / "other").write_bytes(b"unrelated")
    assert check(tmp_path, key, bad=[INDEX], staging=True)[0] == 1
    assert (dist / INDEX).read_bytes() == DATA
    assert (dist / "other").read_bytes() == b"unrelated"
    assert not (tmp_path / "dists").exists()
