"""占位密钥检查，规则和 Java 端 SecretGuard 相同。

INTERNAL_TOKEN 仍是 change-me 开头的占位值时：
- 只监听本机（127.0.0.1 / localhost / ::1）：打印警告，允许启动；
- 监听其他地址（例如 Docker Compose 里的 0.0.0.0）：拒绝启动。
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


def is_placeholder(value: str) -> bool:
    return not value or not value.strip() or value.strip().startswith("change-me")


def is_loopback(host: str) -> bool:
    h = (host or "").strip().lower()
    return h in {"localhost", "::1"} or h.startswith("127.")


def check_internal_token(host: str, token: str) -> str:
    """返回提示文字；需要拒绝启动时抛出 RuntimeError。"""
    if not is_placeholder(token):
        return ""
    message = "INTERNAL_TOKEN 仍是 change-me 占位值"
    if is_loopback(host):
        logger.warning("%s。当前只监听本机地址 %s，允许继续；对外提供服务前请在 .env 里换成随机值。", message, host)
        return message
    raise RuntimeError(message + f"，且监听地址 {host} 不是本机地址，拒绝启动。请在 .env 里设置随机的 INTERNAL_TOKEN。")
