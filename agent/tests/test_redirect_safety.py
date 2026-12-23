"""下载仓库 zip 时的跳转也要检查目标主机，不能跟着跳到未允许的地址。"""

import io
import zipfile

import httpx
import pytest

from app import repo_fetch
from app.repo_fetch import RepoRejected


def _zip_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("repo-main/a.py", "def f():\n    return 1\n")
    return buf.getvalue()


def test_zip_download_rejects_redirect_to_other_host(monkeypatch, tmp_path):
    monkeypatch.setattr(repo_fetch, "resolve_commit", lambda *a: ("abc123", "main"))
    seen = []

    def handler(request):
        seen.append(str(request.url))
        if request.url.host == "codeload.github.com":
            return httpx.Response(302, headers={"location": "http://127.0.0.1:9/internal"})
        return httpx.Response(200, content=_zip_bytes())

    real_client = httpx.Client

    def fake_client(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(handler)
        return real_client(*args, **kwargs)

    monkeypatch.setattr(repo_fetch.httpx, "Client", fake_client)
    with pytest.raises(RepoRejected):
        repo_fetch.download_repo("https://github.com/ice723/zhiqi-kb-pro", tmp_path)
    assert not any("127.0.0.1" in url for url in seen), seen
