"""题目引用必须能在索引里对上。对不上就把合法范围告诉出题方，让它重试。"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

IDENT_RE = re.compile(r"\b([A-Z][A-Za-z0-9]+|[a-z][A-Za-z0-9]{2,})\b")


def path_stem(file_path: str) -> str:
    name = file_path.replace("\\", "/").split("/")[-1]
    return name.rsplit(".", 1)[0]


class CiteError(ValueError):
    def __init__(self, message: str, valid_ranges: List[Dict[str, Any]]):
        super().__init__(message)
        self.valid_ranges = valid_ranges


def index_maps(files: List[Dict[str, Any]], symbols: List[Dict[str, Any]]):
    file_lines = {item["file_path"]: int(item["line_count"]) for item in files}
    names = {item["symbol_name"] for item in symbols if item.get("symbol_name")}
    by_file: Dict[str, List[Dict[str, Any]]] = {}
    for item in symbols:
        by_file.setdefault(item["file_path"], []).append(item)
    return file_lines, names, by_file


def validate_missing_topic(requirement: str, symbols: List[Dict[str, Any]],
                          question: Dict[str, Any] | None = None) -> None:
    """索引里没有相关实现时，题目不能拿无关代码充数。有相近实现时只允许引用那些对比位置。"""
    from app.topic_match import compare_symbols, related_symbols

    hits = related_symbols(requirement, symbols)
    valid_ranges = [
        {
            "file": item["file_path"],
            "symbol": item["symbol_name"],
            "kind": item["symbol_kind"],
            "start": item["start_line"],
            "end": item["end_line"],
        }
        for item in hits[:20]
    ]
    if hits:
        raise CiteError("索引里其实有相关实现，不能按“没有找到”出题", valid_ranges)
    refs = (question or {}).get("code_refs") or []
    if not refs:
        return
    allowed = {
        (item.get("file_path"), item.get("symbol_name"))
        for item in compare_symbols(requirement, symbols)
    }
    for ref in refs:
        key = (str(ref.get("file") or ""), str(ref.get("symbol") or ""))
        if key not in allowed:
            raise CiteError("索引里没有该主题的实现，不能引用无关代码", valid_ranges)


def validate_refs(refs: List[Dict[str, Any]], files: List[Dict[str, Any]],
                  symbols: List[Dict[str, Any]], question_text: str = "") -> None:
    file_lines, names, by_file = index_maps(files, symbols)
    valid_ranges = [
        {
            "file": item["file_path"],
            "symbol": item["symbol_name"],
            "kind": item["symbol_kind"],
            "start": item["start_line"],
            "end": item["end_line"],
        }
        for item in symbols
        if item.get("symbol_kind") in {"类", "接口", "方法", "枚举", "记录"}
    ][:40]
    if not refs:
        raise CiteError("题目没有给出代码引用", valid_ranges)
    for ref in refs:
        path = str(ref.get("file") or ref.get("file_path") or "")
        start = int(ref.get("start") or ref.get("start_line") or 0)
        end = int(ref.get("end") or ref.get("end_line") or 0)
        if path not in file_lines:
            raise CiteError(f"引用了不存在的文件：{path}", valid_ranges)
        max_line = file_lines[path]
        if start < 1 or end < start or end > max_line:
            raise CiteError(
                f"行号超出范围：{path} {start}-{end}，该文件共 {max_line} 行",
                valid_ranges,
            )
        # 引用区间应至少盖住该文件里的一个符号，避免随便指几行空注释
        covered = False
        for symbol in by_file.get(path, []):
            if symbol["start_line"] <= end and symbol["end_line"] >= start:
                covered = True
                break
        if not covered:
            raise CiteError(f"引用区间没有落到任何已索引符号上：{path}:{start}-{end}", valid_ranges)

    # 题目里点名的类名 / 方法名必须在索引中。普通英文单词放过。
    mentioned = set(re.findall(r"\b([A-Z][A-Za-z0-9]{2,})\b", question_text or ""))
    mentioned |= set(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", question_text or ""))
    skip = {
        "JSON", "HTTP", "HTTPS", "SSE", "JWT", "API", "SQL", "PDF", "JD", "RAG", "LLM",
        "Vue", "Java", "Python", "Spring", "Boot", "MySQL", "Redis", "Docker", "Feign",
        "GitHub", "Gitee", "Mock", "Token", "Bearer",
        "Kafka", "Rabbit", "RabbitMQ", "Redis", "MQ", "REST", "Rest", "MyBatis", "MongoDB", "Milvus", "FastAPI", "LangGraph", "LangChain", "Elasticsearch",
    }
    file_stems = {path_stem(item["file_path"]) for item in files}
    unknown = [name for name in mentioned if name not in names and name not in skip and name not in file_stems]
    # 只拦截看起来像代码标识符、却完全不在仓库里的名字
    fabricated = [name for name in unknown if name[0].isupper() or "_" in name]
    if fabricated:
        raise CiteError("题目提到了索引里没有的标识符：" + "、".join(fabricated[:8]), valid_ranges)


def retry_hint(error: CiteError) -> str:
    lines = ["上次引用未通过程序校验：" + str(error), "只能从下面这些真实位置里选："]
    for item in error.valid_ranges[:20]:
        lines.append(f"- {item['file']} {item['symbol']} ({item['kind']}) 行 {item['start']}-{item['end']}")
    return "\n".join(lines)
