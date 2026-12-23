"""安全默认值和测试隔离的回归。"""
import os
import subprocess
import sys

import pytest

from app.secret_guard import check_internal_token


def test_placeholder_token_on_loopback_only_warns():
    assert check_internal_token("127.0.0.1", "change-me-internal-token")


def test_placeholder_token_on_public_address_refuses():
    with pytest.raises(RuntimeError):
        check_internal_token("0.0.0.0", "change-me-internal-token")


def test_random_token_on_public_address_is_allowed():
    assert check_internal_token("0.0.0.0", "a-random-token") == ""


def test_default_agent_host_is_loopback():
    env = {k: v for k, v in os.environ.items() if k != "AGENT_HOST"}
    out = subprocess.run([sys.executable, "-c", "from app.config import settings; print(settings.host)"],
                         capture_output=True, text=True, env=env, check=True)
    assert out.stdout.strip() == "127.0.0.1"


def test_leftover_llm_environment_does_not_change_test_mode():
    from app.config import settings
    assert settings.use_mock
