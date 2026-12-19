# SPDX-License-Identifier: Apache-2.0
import hashlib
import io
import shutil
import subprocess
import threading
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


def check(root, key, *, need=(), response=DATA, staging=False, stop=lambda: None,
          report=lambda line: None, **options):
    called = []

    def fetch(path, out, size, check_stop):
        called.append(path)
        if response is None:
            return False
        out.write(response)
        return True

    selection = meta.Selection({"stable": "demo"}, {"dists/demo/" + x for x in need})
    result = meta.check_metadata(root, ["stable"], key, selection, fetch, report, stop,
                                 staging=staging, **options)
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


def test_retry_repairs_only_fetched_staged_indexes(tmp_path, signing):
    dist = tmp_path / ".temp/dists/demo"
    key = signing(dist, release({INDEX: DATA, "other": DATA}))
    (dist / INDEX).parent.mkdir(parents=True)
    (dist / "other").write_bytes(b"unrelated")
    assert check(tmp_path, key, need=[INDEX], staging=True)[0] == 1
    assert (dist / INDEX).read_bytes() == DATA
    assert (dist / "other").read_bytes() == b"unrelated"
    assert not (tmp_path / "dists").exists()


def test_cache_only_pdiff_chain(tmp_path, signing):
    patch_data = b"patch"
    digest = hashlib.sha256(patch_data).hexdigest()
    index = f"SHA256-Download:\n {digest} 5 changes.gz\n".encode()
    name = "main/binary-amd64/Packages.diff"
    key = signing(tmp_path / "dists/demo", release({name + "/Index": index}))
    folder = tmp_path / ".temp/dists/demo" / name
    folder.mkdir(parents=True)
    (folder / "Index").write_bytes(index)
    (folder / "changes.gz").write_bytes(b"wrong")
    result, urls = check(tmp_path, key, need=[name + "/changes.gz"], response=patch_data)
    assert result == 1 and urls == [f"dists/stable/{name}/by-hash/SHA256/{digest}"]
    assert (folder / "changes.gz").read_bytes() == patch_data
    assert not (tmp_path / "dists/demo" / name).exists()


def test_no_hash_fallback_on_untrusted_pdiff(tmp_path, signing):
    name = "main/binary-amd64/Packages.diff"
    key = signing(tmp_path / "dists/demo", release({name + "/Index": b"trusted"}))
    folder = tmp_path / ".temp/dists/demo" / name
    folder.mkdir(parents=True)
    (folder / "Index").write_bytes(b"not signed")
    with pytest.raises(meta.MetadataError):
        check(tmp_path, key, need=[name + "/changes.gz"], response=None)


def test_multiple_algorithms_no_unchecked_fallback(tmp_path, signing):
    dist = tmp_path / "dists/demo"
    digest = hashlib.sha512(DATA).hexdigest()
    key = signing(dist, release({INDEX: DATA}) + f"SHA512:\n {digest} {len(DATA)} {INDEX}\n".encode())
    (dist / INDEX).parent.mkdir(parents=True)
    (dist / INDEX).write_bytes(b"bad")
    with patch.object(meta, "matches", wraps=meta.matches) as verify:
        assert check(tmp_path, key)[1][0].endswith("by-hash/SHA512/" + digest)
        assert len(verify.call_args.args[1].hashes) == 2


def test_disabled_by_hash_and_unknown_index_fail_closed(tmp_path, signing):
    dist = tmp_path / "dists/demo"
    key = signing(dist, release({INDEX: DATA}, field="no"))
    (dist / INDEX).parent.mkdir(parents=True)
    with patch.object(meta, "replace_from_hash") as fetch:
        with pytest.raises(meta.MetadataError, match="inkonsistent"):
            check(tmp_path, key, need=[INDEX])
        with pytest.raises(meta.MetadataError, match="Keine signierte"):
            check(tmp_path, key, need=["main/new.gz"])
        fetch.assert_not_called()


def test_cancel_before_rename_keeps_old_index(tmp_path, signing):
    dist = tmp_path / "dists/demo"
    key = signing(dist, release({INDEX: DATA}))
    (dist / INDEX).parent.mkdir(parents=True)
    (dist / INDEX).write_bytes(b"bad")

    def stop():
        if list((dist / INDEX).parent.glob(".dmm-index-*")):
            raise InterruptedError

    with pytest.raises(InterruptedError):
        check(tmp_path, key, stop=stop)
    assert (dist / INDEX).read_bytes() == b"bad"
    assert not list((dist / INDEX).parent.glob(".dmm-index-*"))


def test_download_requires_all_suites_and_rejects_malformed_journal(tmp_path):
    with pytest.raises(meta.MetadataError, match="unvollständig"):
        meta.check_metadata(tmp_path, ["stable"], "", meta.Selection(), None, None, None)
    log = tmp_path / "journal"
    log.write_text("suite\tstable\tdemo\nindex\tdists/demo/index\nbad-package\n")
    state = meta.read_selection(log)
    assert state.bad_packages == 1 and state.downloads == {"dists/demo/index"}
    log.write_text("index\tdists/../../unsafe\n")
    with pytest.raises(meta.MetadataError):
        meta.read_selection(log)


def test_proxy_credentials_are_not_in_command(tmp_path):
    from app import main as app
    mirror = dict(method="https", host="example.invalid", root_path=":deb/", remote_user="tester",
                  extra_options="--proxy=http://proxy.invalid:8080")
    with patch.object(app, "mirror_remote_password_plain", return_value="placeholder"), \
            patch.object(app.subprocess, "run") as process, (tmp_path / "output").open("wb") as target:
        process.return_value.returncode = 0
        assert app.fetch_metadata_by_hash(mirror, "dists/demo/by-hash/SHA256/" + HASH, target, 8, lambda: None)
        assert "placeholder" not in repr(process.call_args.args)
        assert b"placeholder" in process.call_args.kwargs["input"]
        assert process.call_args.args[0][-1].startswith("https://example.invalid/deb/dists/")


def test_error_diagnosis_is_bilingual_and_skips_success():
    from app import main as app
    message = "Integritätsprüfung fehlgeschlagen · Beispiel"
    assert not app.classify_job_error(message, 0)["type"]
    result = app.classify_job_error(message, 1)
    assert result["type"] == "checksum"
    assert all(app.translate_text(result[k], "en") != result[k] for k in ("title", "detail", "action"))


@pytest.mark.parametrize("opts", [{"check_gpg": False}, {"allow_unsigned": True}])
@pytest.mark.parametrize("staged", [False, True])
def test_unsigned_release_still_checks_and_repairs(tmp_path, opts, staged):
    dist = (tmp_path / ".temp" if staged else tmp_path) / "dists/demo"
    (dist / INDEX).parent.mkdir(parents=True)
    (dist / "Release").write_bytes(release({INDEX: DATA}))
    (dist / INDEX).write_bytes(b"bad")
    messages = []
    with pytest.raises(meta.MetadataError, match="inkonsistent"):
        check(tmp_path, "", need=[INDEX], staging=staged, response=b"wrong", **opts)
    assert (dist / INDEX).read_bytes() == b"bad"
    count, urls = check(tmp_path, "", need=[INDEX], staging=staged, report=messages.append, **opts)
    assert count == 1 and urls == [f"dists/stable/main/binary-amd64/by-hash/SHA256/{HASH}"]
    assert (dist / INDEX).read_bytes() == DATA
    assert any("WARNUNG" in line and "ohne Herkunftsnachweis" in line for line in messages)
    assert not any("Release-Signatur geprüft" in line for line in messages)


@pytest.mark.parametrize("form", ["Release.gpg", "InRelease"])
@pytest.mark.parametrize("fault", ["unknown-key", "corrupt"])
def test_missing_signature_option_rejects_bad_signatures(tmp_path, signing, form, fault):
    dist = tmp_path / "dists/demo"
    key = signing(dist, release({INDEX: DATA}), (form,))
    if fault == "corrupt":
        (dist / form).write_bytes(b"broken")
    else:
        key = str(tmp_path / "unknown.gpg")
    with patch.object(meta, "replace_from_hash") as fetch, pytest.raises(meta.MetadataError, match="Signatur"):
        check(tmp_path, key, need=[INDEX], allow_unsigned=True, allow_missing_release=True)
    fetch.assert_not_called()


def test_no_check_gpg_uses_plain_release_without_gpgv(tmp_path):
    dist = tmp_path / "dists/demo"
    (dist / INDEX).parent.mkdir(parents=True)
    (dist / INDEX).write_bytes(DATA)
    (dist / "Release").write_bytes(release({INDEX: DATA}))
    (dist / "InRelease").write_bytes(b"untrusted")
    with patch.object(meta.subprocess, "run") as verify:
        assert check(tmp_path, "", check_gpg=False) == (0, [])
    verify.assert_not_called()


@pytest.mark.parametrize("opts", [{"check_gpg": False}, {"allow_unsigned": True}, {"allow_missing_release": True}])
def test_relaxed_settings_cannot_skip_bad_release_or_missing_hashes(tmp_path, opts):
    dist = tmp_path / "dists/demo"
    dist.mkdir(parents=True)
    for data in [b"", b"SHA256:\n invalid\n", release({"../../bad": DATA})]:
        (dist / "Release").write_bytes(data)
        with pytest.raises(meta.MetadataError):
            check(tmp_path, "", **opts)


def test_missing_release_is_explicit_and_scoped_to_journal_suite(tmp_path, signing):
    journal = tmp_path / "journal"
    journal.write_text("suite\tlegacy\tlegacy\nmissing-release\tlegacy\nindex\tdists/legacy/Packages.gz\n"
                       "suite\tstable\tdemo\nindex\tdists/demo/" + INDEX + "\n")
    selection = meta.read_selection(journal)
    dist = tmp_path / "dists/demo"
    key = signing(dist, release({INDEX: DATA}))
    (dist / INDEX).parent.mkdir(parents=True)
    (dist / INDEX).write_bytes(DATA)
    messages = []
    args = (tmp_path, ["stable", "legacy"], key, selection, None, messages.append, lambda: None)
    with pytest.raises(meta.MetadataError, match="Release-Datei fehlt"):
        meta.check_metadata(*args)
    with patch.object(meta, "replace_from_hash") as repair:
        assert meta.check_metadata(*args, allow_missing_release=True) == 0
        assert any("legacy" in m and "WARNUNG" in m for m in messages)
        assert any("stable" in m and "Signatur geprüft" in m for m in messages)
        repair.assert_not_called()
        (dist / INDEX).write_bytes(b"bad")
        repair.return_value = False
        with pytest.raises(meta.MetadataError, match="inkonsistent"):
            meta.check_metadata(*args, allow_missing_release=True)
        repair.assert_called_once()


def test_missing_release_option_never_masks_local_loss_or_absent_signature(tmp_path):
    dist = tmp_path / "dists/demo"
    dist.mkdir(parents=True)
    for data in [None, release({INDEX: DATA})]:
        if data:
            (dist / "Release").write_bytes(data)
        with pytest.raises(meta.MetadataError, match="Signierte Release-Datei fehlt"):
            check(tmp_path, "", allow_missing_release=True)
    with pytest.raises(meta.MetadataError, match="unvollständig"):
        meta.check_metadata(tmp_path, ["stable"], "", meta.Selection(), None, None, None,
                            allow_missing_release=True)


def test_signature_flags_in_values_do_not_override_profile():
    from app import main as app
    mirror = dict(target_path=str(app.MIRROR_BASE / "demo"), dists="stable",
                  extra_options="--ignore=--no-check-gpg")
    with patch.object(meta, "check_metadata") as verify:
        app.verify_job_metadata(mirror, meta.Selection(), io.StringIO(), threading.Event())
        assert verify.call_args.kwargs["check_gpg"] is True


@pytest.mark.parametrize("release_bytes", [
    b"Suite: stable\nComponents: main", b"Suite: stable \t\nComponents: main\t\n",
    b"Suite: stable\r\nComponents: main\r\n",
])
def test_cleartext_line_formatting_only(release_bytes):
    assert meta.same_release_content(release_bytes, b"Suite: stable\nComponents: main\n")


@pytest.mark.parametrize("different", [
    b"Suite: testing\nComponents: main\n", b"Suite:  stable\nComponents: main\n",
    b" Suite: stable\nComponents: main\n", b"Suite: stable\n\nComponents: main\n",
    b"Suite: stable\nComponents: main\n\n", b"Suite: stable\rComponents: main\n",
    b"Suite: stable\nComponents: main\x00\n",
])
def test_cleartext_comparison_preserves_structure(different):
    assert not meta.same_release_content(different, b"Suite: stable\nComponents: main\n")


@pytest.mark.parametrize("style", ["docker", "scpcom"])
def test_signed_metadata_can_round_trip_cleartext_formatting(tmp_path, signing, style):
    dist = tmp_path / "dists/demo"
    data = release({INDEX: DATA})
    if style == "docker":
        data = data.removesuffix(b"\n")
    else:
        data = data.replace(b"Suite: stable\n", b"Suite: stable \n")
    key = signing(dist, data)
    (dist / INDEX).parent.mkdir(parents=True)
    (dist / INDEX).write_bytes(DATA)
    assert check(tmp_path, key, need=[INDEX]) == (0, [])
    assert (dist / "Release").read_bytes() == data


def test_detached_signature_still_covers_original_bytes(tmp_path, signing):
    dist = tmp_path / "dists/demo"
    data = release({INDEX: DATA})
    key = signing(dist, data)
    (dist / "Release").write_bytes(data.removesuffix(b"\n"))
    with pytest.raises(meta.MetadataError, match="Signatur"):
        check(tmp_path, key)


def test_two_valid_signatures_with_different_checksums_fail(tmp_path, signing):
    dist = tmp_path / "dists/demo"
    key = signing(dist, release({INDEX: DATA}), ("InRelease",))
    signing(dist, release({INDEX: b"bad"}), ("Release.gpg",))
    with pytest.raises(meta.MetadataError, match="stimmen nicht"):
        check(tmp_path, key)


@pytest.mark.parametrize("name", ["Release", "./Release"])
def test_manifest_header_is_not_a_repair_target(tmp_path, signing, name):
    dist = tmp_path / "dists/demo"
    nested = "main/binary-amd64/Release"
    header = b"Suite: stable\n"
    data = release({name: header, nested: DATA, INDEX: DATA})
    data += f"SHA512:\n {hashlib.sha512(header).hexdigest()} {len(header)} {name}\n".encode()
    key = signing(dist, data)
    (dist / INDEX).parent.mkdir(parents=True)
    (dist / INDEX).write_bytes(DATA)
    (dist / nested).write_bytes(b"bad")
    assert check(tmp_path, key) == (1, [f"dists/stable/main/binary-amd64/by-hash/SHA256/{HASH}"])
    assert (dist / "Release").read_bytes() == data and (dist / nested).read_bytes() == DATA
    with pytest.raises(meta.MetadataError, match="Keine signierte"):
        check(tmp_path, key, need=["Release"])


def test_self_entry_is_not_a_standalone_index_or_permission_to_replace_signature():
    with pytest.raises(meta.MetadataError, match="Keine SHA256"):
        meta.parse_release(release({"Release": DATA}))
    for reserved in ("Release.gpg", "InRelease"):
        with pytest.raises(meta.MetadataError, match="verweist"):
            meta.parse_release(release({reserved: DATA, INDEX: DATA}))
    with pytest.raises(meta.MetadataError, match="Widersprüchliche"):
        meta.parse_release(release({"Release": DATA, "./Release": DATA, INDEX: DATA}))
