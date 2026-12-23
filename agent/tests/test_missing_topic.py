"""索引里没有的主题不能拿无关代码充数；有相近实现时可以引用对比。"""

from app.cite import validate_missing_topic
from app.interview_logic import generate_question, pick_topics


SYMBOLS = [
    {"file_path": "ai-engine/config/env_loader.py", "symbol_kind": "方法",
     "symbol_name": "_load_env", "start_line": 18, "end_line": 24, "language": "python", "owner": ""},
    {"file_path": "backend/src/main/java/cn/zhiqi/kb/RabbitConfig.java", "symbol_kind": "类",
     "symbol_name": "RabbitConfig", "start_line": 10, "end_line": 40, "language": "java", "owner": ""},
    {"file_path": "backend/src/main/java/cn/zhiqi/kb/RabbitConfig.java", "symbol_kind": "方法",
     "symbol_name": "rabbitTemplate", "start_line": 20, "end_line": 32, "language": "java", "owner": "RabbitConfig"},
]
FILES = [
    {"file_path": item["file_path"], "line_count": item["end_line"], "language": item["language"]}
    for item in SYMBOLS
]
SNIPPETS = {item["file_path"]: "\n".join(["// line"] * item["end_line"]) for item in SYMBOLS}


def test_kafka_topic_without_code_does_not_cite_unrelated_symbol():
    topics = pick_topics(
        [{"requirement": "熟悉 Kafka 消息队列", "status": "RESUME_ONLY", "code_evidence": []}],
        [],
        SYMBOLS,
    )
    question = generate_question(topics[0], FILES, SYMBOLS, SNIPPETS)
    assert "Kafka" in question["question"]
    assert "_load_env" not in question["question"]
    assert "env_loader.py" not in question["question"]
    assert question["code_refs"] == []
    validate_missing_topic("熟悉 Kafka 消息队列", SYMBOLS, question)


def test_kafka_topic_can_cite_rabbit_for_comparison():
    topics = pick_topics(
        [{
            "requirement": "熟悉 Kafka 消息队列",
            "status": "RESUME_ONLY",
            "code_evidence": [],
            "compare_evidence": [{
                "file": "backend/src/main/java/cn/zhiqi/kb/RabbitConfig.java",
                "start": 20, "end": 32, "symbol": "rabbitTemplate", "owner": "RabbitConfig",
            }],
        }],
        [],
        SYMBOLS,
    )
    question = generate_question(topics[0], FILES, SYMBOLS, SNIPPETS)
    assert "Kafka" in question["question"]
    assert question["code_refs"]
    assert question["code_refs"][0]["symbol"] == "rabbitTemplate"
    assert "_load_env" not in question["question"]


def test_weak_point_review_keeps_original_topic():
    topics = pick_topics(
        [{"requirement": "熟悉 Kafka 消息队列", "status": "RESUME_ONLY", "code_evidence": []}],
        [{
            "topic": "熟悉 Kafka 消息队列",
            "point_text": "说明这项经历做在哪里",
            "status": "待复习",
            "code_ref": {"question_kind": "missing_impl", "requirement": "熟悉 Kafka 消息队列"},
        }],
        SYMBOLS,
    )
    question = generate_question(topics[0], FILES, SYMBOLS, SNIPPETS)
    assert "熟悉 Kafka 消息队列" in (topics[0].get("origin_topic") or topics[0]["topic"])
    assert "_load_env" not in question["question"]
    assert "这项经历" in question["question"] or "Kafka" in question["question"]
