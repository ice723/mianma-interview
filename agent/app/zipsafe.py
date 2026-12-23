"""只读解压。防路径穿越、符号链接和 zip 炸弹，绝不执行仓库里的任何文件。"""

from __future__ import annotations

import os
import stat
import zipfile
from pathlib import Path
from typing import Iterable, List, Tuple

from app.config import settings

SKIP_DIR_NAMES = {
    ".git", ".svn", ".hg", "node_modules", "target", "dist", "build",
    ".idea", ".vscode", "__pycache__", ".venv", "venv", "vendor",
}
SKIP_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip", ".jar",
    ".class", ".exe", ".dll", ".so", ".dylib", ".woff", ".woff2", ".ttf",
    ".mp3", ".mp4", ".7z", ".gz", ".tar", ".rar", ".bin",
}


class ZipRejected(ValueError):
    pass


def _is_within(base: Path, target: Path) -> bool:
    try:
        target.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def inspect_zip(zip_path: Path) -> None:
    size = zip_path.stat().st_size
    if size > settings.max_zip_bytes:
        raise ZipRejected(f"压缩包超过 {settings.max_zip_bytes} 字节上限")
    with zipfile.ZipFile(zip_path) as zf:
        infos = zf.infolist()
        if len(infos) > settings.max_file_count:
            raise ZipRejected(f"文件数超过 {settings.max_file_count} 上限")
        total_uncompress = 0
        total_compress = 0
        for info in infos:
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or name.startswith("../") or "/../" in f"/{name}/":
                raise ZipRejected(f"拒绝路径穿越：{info.filename}")
            if ":" in name.split("/")[0]:
                raise ZipRejected(f"拒绝绝对路径：{info.filename}")
            # Unix 符号链接的外部属性高 16 位是文件类型
            mode = (info.external_attr >> 16) & 0xFFFF
            if stat.S_ISLNK(mode):
                raise ZipRejected(f"拒绝符号链接：{info.filename}")
            total_uncompress += info.file_size
            total_compress += max(info.compress_size, 1)
            if info.file_size > settings.max_single_file_bytes * 4:
                raise ZipRejected(f"单文件过大：{info.filename}")
        if total_uncompress > settings.max_unzip_bytes:
            raise ZipRejected("解压后体积超过上限，疑似 zip 炸弹")
        if total_compress > 0 and total_uncompress / total_compress > settings.max_compress_ratio:
            raise ZipRejected("压缩比异常，疑似 zip 炸弹")


def safe_extract(zip_path: Path, dest: Path) -> Path:
    inspect_zip(zip_path)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            target = dest / name
            if not _is_within(dest, target):
                raise ZipRejected(f"拒绝写出到目标目录之外：{info.filename}")
            if name.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, open(target, "wb") as out:
                remaining = settings.max_single_file_bytes * 4
                while True:
                    chunk = src.read(64 * 1024)
                    if not chunk:
                        break
                    remaining -= len(chunk)
                    if remaining < 0:
                        raise ZipRejected(f"解压时单文件超限：{info.filename}")
                    out.write(chunk)
    return dest


def iter_source_files(root: Path) -> Iterable[Path]:
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIR_NAMES and not d.startswith(".")]
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.suffix.lower() in SKIP_SUFFIXES:
                continue
            if path.is_symlink():
                continue
            count += 1
            if count > settings.max_file_count:
                raise ZipRejected(f"可解析文件数超过 {settings.max_file_count} 上限")
            yield path


def read_text(path: Path) -> str | None:
    if path.stat().st_size > settings.max_single_file_bytes:
        return None
    raw = path.read_bytes()
    if b"\x00" in raw[:4096]:
        return None
    for encoding in ("utf-8", "gbk", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def list_relative_files(root: Path) -> List[Tuple[str, Path]]:
    items = []
    for path in iter_source_files(root):
        rel = path.relative_to(root).as_posix()
        items.append((rel, path))
    return items
