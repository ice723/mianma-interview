"""入库和发给模型前，把疑似密钥换成占位符。宁可多打码，也不要把仓库里的密钥写进库。

只替换像密钥的字面量，不改函数调用。否则 `api_key=env_str(...)` 会被截断，语法解析会误报失败。
"""

from __future__ import annotations

import re

_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{16,}\b"),
    re.compile(r"(?i)(jdbc:[^\s]+password=)[^\s&]+"),
]

_ASSIGN = re.compile(
    r"(?i)\b((?:api[_-]?key|secret|token|password|passwd|pwd)\s*[=:]\s*)"
    r"(?:(['\"])([^'\"]+)\2|([^\s'\";,)]+))"
)


def redact(text: str) -> str:
    if not text:
        return text
    out = text
    for pattern in _PATTERNS:
        out = pattern.sub("[已脱敏]", out)
    return _ASSIGN.sub(_redact_assignment, out)


def _redact_assignment(match: re.Match) -> str:
    prefix = match.group(1)
    quote = match.group(2) or ""
    value = match.group(3) if quote else (match.group(4) or "")
    # 函数调用、属性读取，以及 secret / token 这类变量名，不是密钥字面量
    if not quote and ("(" in value or value.endswith(")") or "." in value):
        return match.group(0)
    if not quote and value.lower() in {"secret", "token", "password", "passwd", "pwd", "apikey", "api_key"}:
        return match.group(0)
    if len(value) < 6:
        return match.group(0)
    return f"{prefix}{quote}[已脱敏]{quote}"
