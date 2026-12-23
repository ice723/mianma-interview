"""按主题词在索引里找相关符号。点名 Kafka 时不把 Rabbit 算成同一实现。"""

from __future__ import annotations

import re
from typing import Any, Dict, List

KEYWORD_HINTS = [
    ("Spring Boot", ["spring", "springboot", "spring boot"]),
    ("权限", ["权限", "permission", "acl", "jwt", "登录"]),
    ("消息队列", ["消息队列", "rabbit", "kafka", "mq"]),
    ("缓存", ["缓存", "redis", "cache"]),
    ("向量检索", ["向量", "milvus", "embedding", "检索"]),
    ("SSE", ["sse", "流式"]),
    ("微服务调用", ["feign", "rpc", "服务发现", "eureka"]),
    ("MySQL", ["mysql", "数据库", "jdbc"]),
    ("Python", ["python", "fastapi", "langgraph"]),
    ("Vue", ["vue", "前端"]),
    ("Docker", ["docker", "compose"]),
    ("RAG", ["rag", "知识库", "问答"]),
]

COMPARE_HINTS = {
    "kafka": ["rabbit", "rabbitmq", "amqp"],
}


def tokens(text: str) -> List[str]:
    parts = re.findall(r"[A-Za-z][A-Za-z0-9_\-]{1,}|[\u4e00-\u9fff]{2,}", text or "")
    return [p.lower() for p in parts]


def ident_tokens(text: str) -> set:
    found = set()
    for part in re.findall(r"[A-Za-z]+|[0-9]+", text or ""):
        found.add(part.lower())
        for piece in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", part):
            found.add(piece.lower())
    return found


def is_test_path(path: str) -> bool:
    parts = (path or "").replace("\\", "/").lower().split("/")
    if any(part in {"test", "tests", "testing"} for part in parts):
        return True
    name = parts[-1] if parts else ""
    return name.startswith("test_") or name.endswith("test.java") or name.endswith("tests.java")


def keyword_hit(keyword: str, name: str, path: str) -> bool:
    if not keyword:
        return False
    if re.search(r"[\u4e00-\u9fff]", keyword):
        return keyword in (name or "") or keyword in (path or "")
    found = ident_tokens(name) | ident_tokens(path)
    return keyword.lower() in found


def requirement_keys(req_text: str) -> List[str]:
    keys = tokens(req_text)
    lower = (req_text or "").lower()
    for title, hints in KEYWORD_HINTS:
        hit_hints = [h for h in hints if h in lower]
        if title.lower() not in lower and not hit_hints:
            continue
        specific = [h for h in hit_hints if h.isascii()]
        if specific:
            keys.extend(specific)
        else:
            keys.extend(hints)
    return [k for k in dict.fromkeys(keys) if len(k) >= 3][:12]


def related_symbols(requirement: str, symbols: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keys = requirement_keys(requirement)
    hits = []
    wants_python = "python" in (requirement or "").lower()
    wants_java = "java" in (requirement or "").lower() or "spring" in (requirement or "").lower()
    for symbol in symbols:
        if symbol.get("symbol_kind") == "文件":
            continue
        path = symbol.get("file_path") or ""
        if is_test_path(path):
            continue
        name = symbol.get("symbol_name") or ""
        span = int(symbol.get("end_line") or 0) - int(symbol.get("start_line") or 0)
        if span < 2 and symbol.get("symbol_kind") == "方法":
            continue
        score = sum(3 for k in keys if keyword_hit(k, name, "")) + sum(1 for k in keys if keyword_hit(k, "", path))
        if score == 0 and span >= 4:
            if wants_python and symbol.get("language") == "python":
                score = 1
            elif wants_java and symbol.get("language") == "java":
                score = 1
        if score:
            hits.append(symbol)
    return hits


def compare_symbols(requirement: str, symbols: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    lower = (requirement or "").lower()
    keys: List[str] = []
    for name, hints in COMPARE_HINTS.items():
        if name in lower:
            keys.extend(hints)
    if not keys:
        return []
    hits = []
    for symbol in symbols:
        if symbol.get("symbol_kind") == "文件":
            continue
        path = symbol.get("file_path") or ""
        if is_test_path(path):
            continue
        name = symbol.get("symbol_name") or ""
        if any(keyword_hit(k, name, path) for k in keys):
            hits.append(symbol)
    return hits
