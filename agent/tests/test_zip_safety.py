"""zip 路径穿越、符号链接和 zip 炸弹必须被拒绝。"""

import io
import stat
import zipfile
from pathlib import Path

import pytest

from app.zipsafe import ZipRejected, inspect_zip, safe_extract


def _write_zip(path: Path, entries):
    with zipfile.ZipFile(path, "w") as zf:
        for name, data, extra in entries:
            info = zipfile.ZipInfo(name)
            if extra:
                info.external_attr = extra
            zf.writestr(info, data)


def test_reject_path_traversal(tmp_path):
    zpath = tmp_path / "bad.zip"
    _write_zip(zpath, [("../escape.txt", b"nope", None)])
    with pytest.raises(ZipRejected):
        inspect_zip(zpath)


def test_reject_absolute_path(tmp_path):
    zpath = tmp_path / "abs.zip"
    _write_zip(zpath, [("/tmp/evil.txt", b"nope", None)])
    with pytest.raises(ZipRejected):
        inspect_zip(zpath)


def test_reject_symlink(tmp_path):
    zpath = tmp_path / "link.zip"
    mode = (stat.S_IFLNK | 0o777) << 16
    _write_zip(zpath, [("link", b"target", mode)])
    with pytest.raises(ZipRejected):
        inspect_zip(zpath)


def test_reject_zip_bomb_ratio(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config.settings, "max_compress_ratio", 5)
    zpath = tmp_path / "bomb.zip"
    with zipfile.ZipFile(zpath, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("huge.txt", b"0" * 200_000)
    with pytest.raises(ZipRejected):
        inspect_zip(zpath)


def test_safe_extract_ok(tmp_path):
    zpath = tmp_path / "ok.zip"
    _write_zip(zpath, [("src/Hello.java", b"class Hello {}", None)])
    dest = tmp_path / "out"
    safe_extract(zpath, dest)
    assert (dest / "src" / "Hello.java").read_text() == "class Hello {}"


def test_repo_url_allowlist():
    from app.repo_fetch import RepoRejected, parse_repo_url
    with pytest.raises(RepoRejected):
        parse_repo_url("https://evil.example/owner/repo")
    with pytest.raises(RepoRejected):
        parse_repo_url("http://github.com/ice723/zhiqi-kb-pro")
    with pytest.raises(RepoRejected):
        parse_repo_url("https://127.0.0.1/owner/repo")
    platform, owner, repo = parse_repo_url("https://github.com/ice723/zhiqi-kb-pro")
    assert platform == "github"
    assert owner == "ice723"
    assert repo == "zhiqi-kb-pro"
