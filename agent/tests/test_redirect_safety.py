"""用 git 下载仓库时不跟随跳转，也不会被带到未允许的地址。"""

import subprocess

import pytest

from app import repo_fetch
from app.repo_fetch import RepoRejected


def test_git_download_disables_redirects_and_only_uses_allowed_host(monkeypatch, tmp_path):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        env = kwargs.get("env") or {}
        assert env.get("GIT_TERMINAL_PROMPT") == "0"
        if "ls-remote" in cmd:
            out = b"ref: refs/heads/main\tHEAD\n" + b"a" * 40 + b"\tHEAD\n"
            return subprocess.CompletedProcess(cmd, 0, out, b"")
        if "rev-parse" in cmd:
            return subprocess.CompletedProcess(cmd, 0, b"a" * 40 + b"\n", b"")
        if "fetch" in cmd:
            # 模拟远端要求跳到内网地址：git 配置禁止跳转，所以这里直接失败
            return subprocess.CompletedProcess(cmd, 128, b"", b"unable to access: redirect")
        return subprocess.CompletedProcess(cmd, 0, b"", b"")

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(RepoRejected):
        repo_fetch.download_repo("https://github.com/ice723/zhiqi-kb-pro", tmp_path)
    assert calls
    for cmd in calls:
        assert "http.followRedirects=false" in cmd
        assert "protocol.file.allow=never" in cmd
        for part in cmd:
            if isinstance(part, str) and part.startswith(("http://", "https://")):
                assert part.startswith(("https://github.com/", "https://gitee.com/")), part
            assert "127.0.0.1" not in str(part)


def test_repo_url_outside_allowlist_is_rejected(tmp_path):
    with pytest.raises(RepoRejected):
        repo_fetch.download_repo("https://example.com/ice723/zhiqi-kb-pro", tmp_path)
