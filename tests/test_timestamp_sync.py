# SPDX-License-Identifier: Apache-2.0
"""Timestamp lookups must address the same repository as debmirror."""

import io
import os
from pathlib import Path
from unittest.mock import patch

import pytest

from app import main as app


@pytest.mark.parametrize("root,expected", [
    (":deb/", "deb/"), (":/deb/", "deb/"), ("deb", "deb/"), ("/deb/", "deb/"),
    ("", ""), ("/", ""), (".", ""), (":", ""), (":.", ""),
    (":repo/a:b c/", "repo/a%3Ab%20c/"), ("archive/sub", "archive/sub/"),
])
def test_timestamp_root_is_a_path(root, expected):
    profile = {"method": "https", "host": "mirror.invalid:8443", "root_path": root}
    base = "https://mirror.invalid:8443/" + expected
    assert app.mirror_upstream_base_url(profile) == base
    assert app.mirror_upstream_url(profile, "pool/a+b.deb") == base + "pool/a%2Bb.deb"
    assert app.mirror_upstream_url(profile, "dists/stable", directory=True) == base + "dists/stable/"
    assert profile["root_path"] == root
    with pytest.raises(ValueError):
        app.mirror_upstream_url(profile, "../outside")


@pytest.mark.parametrize("since", [None, 1_800_000_000])
def test_scpcom_sync_skips_root_trace_only(tmp_path, monkeypatch, since):
    monkeypatch.setattr(app, "MIRROR_BASE", tmp_path)
    profile = next(p["values"] for p in app.sample_profiles() if p["key"] == "scpcom-stable-riscv64")
    assert profile["root_path"] == "deb"
    profile["root_path"] = ":deb/"  # Existing profile imported from an older script.
    folder = Path(profile["target_path"])
    for rel in ("project/trace/old-host", "project/trace/current", "project/trace-extra/index",
                "dists/stable/InRelease", "pool/project/trace/package.deb"):
        f = folder / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"fixture")
        os.utime(f, (1_800_000_001, 1_800_000_001))
    seen = set()

    def modified(_opener, _profile, url, _headers):
        seen.add(url)
        return 1_700_000_001, "ok"

    with patch.object(app, "fetch_remote_last_modified", side_effect=modified):
        report = app.synchronize_mirror_timestamps(profile, since_epoch=since, log=io.StringIO())
    assert report["files_checked"] == report["files_updated"] == 3
    assert report["files_failed"] == 0
    base = "http://scpcom.github.io/deb/"
    assert base + "dists/stable/InRelease" in seen
    assert base + "pool/project/trace/package.deb" in seen
    assert base + "project/trace-extra/index" in seen
    assert not any(url.startswith(base + "project/trace/") for url in seen)
    for name in ("old-host", "current"):
        trace = folder / "project" / "trace" / name
        assert trace.stat().st_mtime == 1_800_000_001
        assert trace.read_bytes() == b"fixture"


def test_trace_only_run_has_no_automatic_http_requests(tmp_path, monkeypatch):
    monkeypatch.setattr(app, "MIRROR_BASE", tmp_path)
    target = tmp_path / "mirror"
    trace = target / "project" / "trace"
    trace.mkdir(parents=True)
    (trace / "some-host").write_text("local")
    with patch.object(app, "fetch_remote_last_modified") as request:
        stats = app.synchronize_mirror_timestamps(
            {"method": "https", "host": "mirror.invalid", "target_path": str(target)}, since_epoch=0
        )
    request.assert_not_called()
    assert stats["files_checked"] == stats["directories_checked"] == 0
