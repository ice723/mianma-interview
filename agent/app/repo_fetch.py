"""只允许 github.com / gitee.com 的公开仓库。用 git 浅拉取指定 commit 并打包，记录 commit，不执行仓库代码。"""

from __future__ import annotations

import ipaddress
import re
import socket
from pathlib import Path
from typing import Dict, List, Tuple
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
            target = _checked_redirect(str(resp.url), location)
            resp = client.get(target, headers={"User-Agent": "mianma-interview"})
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


SHA_RE = re.compile(r"^[0-9a-f]{40}$")
BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]{1,200}$")


def _git_env() -> Dict[str, str]:
    import os
    env = dict(os.environ)
    # 不弹账号密码，不读用户或系统的 git 配置，不走任何凭据
    env.update({
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ASKPASS": "",
        "GCM_INTERACTIVE": "never",
    })
    for key in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "all_proxy"):
        env.pop(key, None)
    return env


GIT_SAFE_OPTS = [
    "-c", "http.followRedirects=false",
    "-c", "protocol.file.allow=never",
    "-c", "protocol.ext.allow=never",
    "-c", "core.hooksPath=/dev/null",
    "-c", "credential.helper=",
]


def _git(args: List[str], cwd: Path | None = None, timeout: float = 90) -> str:
    import subprocess
    try:
        proc = subprocess.run(
            ["git", *GIT_SAFE_OPTS, *args],
            cwd=str(cwd) if cwd else None,
            env=_git_env(),
            capture_output=True,
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise RepoRejected("服务器上没有安装 git，无法下载仓库") from exc
    except subprocess.TimeoutExpired as exc:
        raise RepoRejected("下载仓库超时") from exc
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace")
        if "not found" in err.lower() or "does not exist" in err.lower() or "could not be found" in err.lower():
            raise RepoRejected("仓库不存在或不是公开仓库")
        raise RepoRejected("读取仓库失败，请确认是公开仓库，或改为上传 zip")
    return proc.stdout.decode("utf-8", "replace")


def _clone_url(platform: str, owner: str, repo: str) -> str:
    host = "gitee.com" if platform == "gitee" else "github.com"
    return f"https://{host}/{owner}/{repo}.git"


def resolve_commit(platform: str, owner: str, repo: str) -> Tuple[str, str]:
    """用 git ls-remote 读默认分支和最新 commit。不走 GitHub REST 接口，避免未登录每小时 60 次的限制。"""
    out = _git(["ls-remote", "--symref", _clone_url(platform, owner, repo), "HEAD"], timeout=45)
    branch, sha = "", ""
    for line in out.splitlines():
        if line.startswith("ref:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].startswith("refs/heads/"):
                branch = parts[1][len("refs/heads/"):]
        elif line.endswith("\tHEAD") or line.endswith(" HEAD"):
            sha = line.split()[0].lower()
    if not sha or not SHA_RE.match(sha):
        raise RepoRejected("没有读到 commit")
    if not branch or not BRANCH_RE.match(branch):
        branch = "master" if platform == "gitee" else "main"
    return sha, branch


def download_repo(url: str, dest_dir: Path) -> Dict[str, str]:
    """浅拉取指定 commit，再用 git archive 生成 zip，交给原来的安全解压。仓库里的钩子和代码都不会执行。"""
    platform, owner, repo = parse_repo_url(url)
    sha, branch = resolve_commit(platform, owner, repo)
    dest_dir.mkdir(parents=True, exist_ok=True)
    zip_path = dest_dir / "src.zip"
    git_dir = dest_dir / "git-tmp"
    if git_dir.exists():
        _rmtree(git_dir)
    git_dir.mkdir(parents=True)
    try:
        _git(["init", "-q"], cwd=git_dir)
        _git(["fetch", "-q", "--depth", "1", "--no-tags", _clone_url(platform, owner, repo), sha], cwd=git_dir, timeout=180)
        fetched = _git(["rev-parse", "FETCH_HEAD"], cwd=git_dir).strip().lower()
        if fetched != sha:
            raise RepoRejected("下载到的提交和记录的 commit 不一致")
        # 仓库总体积上限：按 git 对象大小粗略限制，避免超大仓库占满磁盘
        size_kb = 0
        for line in _git(["count-objects", "-v"], cwd=git_dir).splitlines():
            if line.startswith("size-pack:") or line.startswith("size:"):
                size_kb += int(line.split(":", 1)[1].strip() or 0)
        if size_kb * 1024 > settings.max_zip_bytes * 4:
            raise ZipRejected("仓库体积超过上限")
        _git(["archive", "--format=zip", "-o", str(zip_path.resolve()), "FETCH_HEAD"], cwd=git_dir)
    finally:
        _rmtree(git_dir)
    if zip_path.stat().st_size > settings.max_zip_bytes:
        raise ZipRejected("下载的压缩包超过大小上限")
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
