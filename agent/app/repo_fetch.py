"""只允许 github.com / gitee.com 的公开仓库。下载 zip，记录 commit，不解压执行。"""

from __future__ import annotations

import ipaddress
import re
import socket
from pathlib import Path
from typing import Dict, Tuple
from urllib.parse import urlparse

import httpx

from app.config import settings
from app.zipsafe import ZipRejected, safe_extract

ALLOWED_HOSTS = {"github.com", "www.github.com", "gitee.com", "www.gitee.com"}
REPO_RE = re.compile(r"^/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


class RepoRejected(ValueError):
    pass


def parse_repo_url(url: str) -> Tuple[str, str, str]:
    raw = (url or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme != "https":
        raise RepoRejected("仓库地址必须是 https")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_HOSTS:
        raise RepoRejected("只允许 github.com 或 gitee.com 的公开仓库")
    if parsed.username or parsed.password or parsed.port:
        raise RepoRejected("仓库地址不能带账号、密码或自定义端口")
    match = REPO_RE.match(parsed.path or "")
    if not match:
        raise RepoRejected("仓库地址格式应为 https://github.com/owner/repo")
    owner, repo = match.group(1), match.group(2)
    platform = "gitee" if "gitee.com" in host else "github"
    _assert_public_host(host)
    return platform, owner, repo


_BLOCKED_NETS = [
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
]


def _blocked_ip(ip: ipaddress._BaseAddress) -> bool:
    return any(ip in net for net in _BLOCKED_NETS)


def _assert_public_host(host: str) -> None:
    """解析域名后拒绝内网地址，降低 SSRF 风险。"""
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise RepoRejected(f"无法解析仓库域名：{host}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        # 不用 is_private：部分环境会把公网站点解析到 198.18.0.0/15 基准测试地址。
        # 这里只拒绝明确的内网、回环和链路本地地址。
        if _blocked_ip(ip):
            raise RepoRejected("仓库域名解析到了非公网地址")


def _get(url: str, timeout: float = 30) -> httpx.Response:
    with httpx.Client(follow_redirects=False, timeout=timeout) as client:
        resp = client.get(url, headers={"User-Agent": "mianma-interview", "Accept": "application/json"})
        # 只跟随仍落在允许名单里的跳转
        hops = 0
        while resp.is_redirect and hops < 3:
            location = resp.headers.get("location") or ""
            parsed = urlparse(location if location.startswith("http") else url)
            host = (urlparse(location).hostname or parsed.hostname or "").lower()
            if host and host not in ALLOWED_HOSTS and host not in {
                "api.github.com", "codeload.github.com", "github.com", "gitee.com",
            }:
                raise RepoRejected(f"拒绝跳转到未允许的地址：{host}")
            resp = client.get(location, headers={"User-Agent": "mianma-interview"})
            hops += 1
        return resp


DOWNLOAD_HOSTS = ALLOWED_HOSTS | {
    "api.github.com", "codeload.github.com",
    # GitHub 下载 zip 时可能跳到它自己的对象存储
    "codeload.githubusercontent.com", "objects.githubusercontent.com",
}


def _checked_redirect(current: str, location: str) -> str:
    target = str(httpx.URL(current).join(location))
    parsed = urlparse(target)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in DOWNLOAD_HOSTS or parsed.port not in (None, 443):
        raise RepoRejected(f"拒绝跳转到未允许的地址：{host or target}")
    _assert_public_host(host)
    return target


def resolve_commit(platform: str, owner: str, repo: str) -> Tuple[str, str]:
    if platform == "github":
        meta = _get(f"https://api.github.com/repos/{owner}/{repo}")
        if meta.status_code == 404:
            raise RepoRejected("仓库不存在或不是公开仓库")
        if meta.status_code >= 400:
            raise RepoRejected(f"读取 GitHub 仓库信息失败 HTTP {meta.status_code}")
        default_branch = meta.json().get("default_branch") or "main"
        commit = _get(f"https://api.github.com/repos/{owner}/{repo}/commits/{default_branch}")
        if commit.status_code >= 400:
            raise RepoRejected(f"读取 commit 失败 HTTP {commit.status_code}")
        sha = commit.json().get("sha") or ""
        if not sha:
            raise RepoRejected("没有读到 commit")
        return sha, default_branch
    meta = _get(f"https://gitee.com/api/v5/repos/{owner}/{repo}")
    if meta.status_code >= 400:
        raise RepoRejected(f"读取 Gitee 仓库信息失败 HTTP {meta.status_code}")
    default_branch = meta.json().get("default_branch") or "master"
    commits = _get(f"https://gitee.com/api/v5/repos/{owner}/{repo}/commits?sha={default_branch}&per_page=1")
    if commits.status_code >= 400:
        raise RepoRejected(f"读取 Gitee commit 失败 HTTP {commits.status_code}")
    data = commits.json()
    sha = ""
    if isinstance(data, list) and data:
        sha = data[0].get("sha") or ""
    if not sha:
        raise RepoRejected("没有读到 commit")
    return sha, default_branch


def download_repo(url: str, dest_dir: Path) -> Dict[str, str]:
    platform, owner, repo = parse_repo_url(url)
    sha, branch = resolve_commit(platform, owner, repo)
    dest_dir.mkdir(parents=True, exist_ok=True)
    zip_path = dest_dir / "src.zip"
    if platform == "github":
        zip_url = f"https://codeload.github.com/{owner}/{repo}/zip/{sha}"
    else:
        zip_url = f"https://gitee.com/{owner}/{repo}/repository/archive/{sha}.zip"
    # 下载 zip 也可能跳转（例如 codeload 跳到对象存储），每一跳都检查协议和主机
    current = zip_url
    with httpx.Client(follow_redirects=False, timeout=60) as client:
        for _ in range(4):
            with client.stream("GET", current, headers={"User-Agent": "mianma-interview"}) as resp:
                if resp.is_redirect:
                    current = _checked_redirect(current, resp.headers.get("location") or "")
                    continue
                if resp.status_code >= 400:
                    raise RepoRejected(f"下载仓库失败 HTTP {resp.status_code}")
                written = 0
                with open(zip_path, "wb") as out:
                    for chunk in resp.iter_bytes():
                        written += len(chunk)
                        if written > settings.max_zip_bytes:
                            raise ZipRejected("下载的压缩包超过大小上限")
                        out.write(chunk)
            break
        else:
            raise RepoRejected("下载仓库时跳转次数过多")
    extract_dir = dest_dir / "src"
    if extract_dir.exists():
        _rmtree(extract_dir)
    safe_extract(zip_path, extract_dir)
    root = _single_root(extract_dir)
    return {
        "platform": platform,
        "owner": owner,
        "repo": repo,
        "commit_sha": sha,
        "branch": branch,
        "root": str(root),
        "zip_path": str(zip_path),
    }


def extract_uploaded_zip(zip_path: Path, dest_dir: Path) -> Path:
    extract_dir = dest_dir / "src"
    if extract_dir.exists():
        _rmtree(extract_dir)
    safe_extract(zip_path, extract_dir)
    return _single_root(extract_dir)


def _single_root(extract_dir: Path) -> Path:
    children = [p for p in extract_dir.iterdir() if p.name != "__MACOSX"]
    if len(children) == 1 and children[0].is_dir():
        return children[0]
    return extract_dir


def _rmtree(path: Path) -> None:
    import shutil
    shutil.rmtree(path, ignore_errors=True)
