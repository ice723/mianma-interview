"""JD 第一行的岗位名称不是一条要求，不应成为面试主题。"""

from app import config
from app.gap import split_jd


def test_job_title_line_is_not_a_requirement(monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    jd = "岗位：AI 应用开发实习生\n1. 熟悉 Java、Spring Boot\n2. 了解 Redis 缓存\n3. 了解 RabbitMQ 消息队列"
    texts = [item["text"] for item in split_jd(jd)]
    assert "岗位：AI 应用开发实习生" not in texts
    assert "熟悉 Java、Spring Boot" in texts
    assert len(texts) == 3


def test_title_only_jd_still_returns_something(monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    assert split_jd("岗位：Java 开发实习生")
