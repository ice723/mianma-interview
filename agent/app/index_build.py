"""扫描已解压目录，生成文件表和符号表。解析失败的文件会记入 parse_errors。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List

from app.index_java import parse_java_file
from app.index_python import parse_python
from app.redact import redact
from app.zipsafe import list_relative_files, read_text


def build_index(root: Path) -> Dict[str, Any]:
    files: List[Dict[str, Any]] = []
    symbols: List[Dict[str, Any]] = []
    snippets: Dict[str, str] = {}
    # 依赖声明、配置、SQL 等非源码文本，只给对照找证据用，不参与出题截取
    aux_texts: Dict[str, str] = {}
    parse_errors: List[Dict[str, str]] = []
    for rel, path in list_relative_files(root):
        text = read_text(path)
        if text is None:
            continue
        safe = redact(text)
        suffix = path.suffix.lower()
        language = "other"
        parsed_symbols: List[Dict[str, Any]] = []
        line_count = max(1, safe.count("\n") + 1)
        parse_error = None
        if suffix == ".java":
            language = "java"
            parsed_symbols, line_count, parse_error = parse_java_file(rel, safe)
        elif suffix == ".py":
            language = "python"
            parsed_symbols, line_count, parse_error = parse_python(rel, safe)
        else:
            parsed_symbols = [{
                "file_path": rel,
                "symbol_kind": "文件",
                "symbol_name": path.name,
                "start_line": 1,
                "end_line": line_count,
                "annotations": [],
                "language": language,
                "owner": "",
            }]
        if parse_error:
            parse_errors.append({"file": rel, "reason": parse_error})
        files.append({
            "file_path": rel,
            "language": language,
            "line_count": line_count,
        })
        symbols.extend(parsed_symbols)
        # 只保留源码文本供出题截取，不把整个仓库塞进模型
        if language in {"java", "python"}:
            snippets[rel] = safe
        elif _is_aux_file(rel):
            aux_texts[rel] = safe
    return {"files": files, "symbols": symbols, "snippets": snippets,
            "aux_texts": aux_texts, "parse_errors": parse_errors}


AUX_NAMES = {
    "pom.xml", "build.gradle", "build.gradle.kts", "requirements.txt", "pyproject.toml",
    "package.json", "application.yml", "application.yaml", "application.properties",
    "docker-compose.yml", "docker-compose.yaml",
}


def _is_aux_file(rel: str) -> bool:
    name = rel.replace(chr(92), "/").split("/")[-1].lower()
    if name in AUX_NAMES or name.startswith("requirements"):
        return True
    return name.endswith(".sql") or name.endswith(".properties")


def slice_lines(snippets: Dict[str, str], file_path: str, start: int, end: int) -> str:
    text = snippets.get(file_path) or ""
    lines = text.splitlines()
    start = max(1, start)
    end = min(len(lines), max(start, end))
    numbered = [f"{i}|{lines[i - 1]}" for i in range(start, end + 1)]
    return "\n".join(numbered)
