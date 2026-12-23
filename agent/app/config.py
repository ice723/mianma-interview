"""从环境变量读取配置。没有 API Key 时自动进入 mock 模式。"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parent
load_dotenv(REPO_ROOT / ".env", override=False)
load_dotenv(ROOT / ".env", override=False)
load_dotenv(override=False)


def env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip()


def env_int(name: str, default: int) -> int:
    try:
        return int(env(name, str(default)))
    except ValueError:
        return default


class Settings:
    host = env("AGENT_HOST", "127.0.0.1")
    port = env_int("AGENT_PORT", 8000)

    internal_token = env("INTERNAL_TOKEN", "change-me-internal-token")
    java_base_url = env("JAVA_BASE_URL", "http://127.0.0.1:8081")

    data_dir = env("DATA_DIR", str(REPO_ROOT / "data"))
    checkpoint_path = env("CHECKPOINT_PATH", str(Path(data_dir) / "checkpoints.sqlite"))
    event_path = env("EVENT_PATH", str(Path(data_dir) / "events.sqlite"))
    repo_store = env("REPO_STORE", str(Path(data_dir) / "repos"))

    llm_mode = env("LLM_MODE", "auto").lower()
    llm_api_base = env("LLM_API_BASE", "https://api.siliconflow.cn/v1")
    llm_api_key = env("LLM_API_KEY", "")
    llm_model = env("LLM_MODEL", "Qwen/Qwen3-8B")
    llm_temperature = float(env("LLM_TEMPERATURE", "0.1"))
    llm_enable_thinking = env("LLM_ENABLE_THINKING", "0") in {"1", "true", "yes"}
    llm_max_tokens = env_int("LLM_MAX_TOKENS", 2048)
    llm_timeout_seconds = env_int("LLM_TIMEOUT_SECONDS", 90)
    # 关闭思考模式时用哪种写法：auto 按接口域名判断（deepseek.com 用 thinking.type，其他用 enable_thinking）；
    # 经本地代理访问 DeepSeek 时域名不是 deepseek.com，要显式设为 deepseek。可选 auto | deepseek | siliconflow
    llm_thinking_style = env("LLM_THINKING_STYLE", "auto").lower()

    # 一场面试的上限：默认最多 6 个主题、12 轮（含追问），到上限正常结束并生成报告
    interview_max_topics = env_int("INTERVIEW_MAX_TOPICS", 6)
    interview_max_turns = env_int("INTERVIEW_MAX_TURNS", 12)

    # 仓库安全上限。学生笔记本和演示仓库都够用，避免 zip 炸弹把磁盘打满。
    max_zip_bytes = env_int("MAX_ZIP_BYTES", 20 * 1024 * 1024)
    max_unzip_bytes = env_int("MAX_UNZIP_BYTES", 80 * 1024 * 1024)
    max_file_count = env_int("MAX_FILE_COUNT", 4000)
    max_single_file_bytes = env_int("MAX_SINGLE_FILE_BYTES", 2 * 1024 * 1024)
    max_compress_ratio = env_int("MAX_COMPRESS_RATIO", 100)

    @property
    def use_mock(self) -> bool:
        if self.llm_mode == "mock":
            return True
        if self.llm_mode == "openai":
            return False
        return self.llm_api_key == ""

    @property
    def model_mode(self) -> str:
        return "mock" if self.use_mock else "openai"


settings = Settings()
