"""推送前验收的回归：题目问到的点要有得分点对应、得分点不留半句、题目背景显示对照说明、失败原因分类。"""

import httpx
import pytest

from app import config
from app.llm import FAILURE_MESSAGES, LlmError, LlmFatalError, classify_failure
from app.question_gen import alignment_problem, generate_main_question, shorten_point, uncovered_asks
from tests.r2_helpers import load_repo

RABBIT_REF = {"file": "backend/src/main/java/cn/zhiqi/kb/IngestConsumer.java", "start": 33, "end": 74,
              "symbol": "onMessage", "owner": "IngestConsumer"}
RABBIT_Q = "IngestConsumer.onMessage 负责什么？请说明它如何防止重复消费、关键处理步骤，以及失败时如何重试和进入死信队列。"
RABBIT_MUST = ["用 Redis 锁和状态检查防止重复消费", "更新文档与任务状态并调用入库，成功后置 READY", "失败更新 FAILED"]


def _model(monkeypatch, outputs):
    from app import question_gen
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(config.settings, "llm_api_key", "fake", raising=False)
    calls = []

    def fake(messages, usage, checker=None):
        calls.append(messages)
        return dict(outputs[min(len(calls) - 1, len(outputs) - 1)])
    monkeypatch.setattr(question_gen, "chat_json", fake)
    return calls


def _rabbit_topic(idx):
    s = next(x for x in idx["symbols"] if x["symbol_name"] == "onMessage" and x["file_path"].endswith("IngestConsumer.java"))
    ref = {"file": s["file_path"], "start": s["start_line"], "end": s["end_line"], "symbol": "onMessage",
           "owner": s.get("owner") or "", "kind": s.get("symbol_kind") or ""}
    return {"topic": "了解 RabbitMQ 消息队列", "origin_topic": "了解 RabbitMQ 消息队列", "code_ref": ref, "question_kind": "code"}


# ---------- 1. 题目问到的点要有得分点对应 ----------

def test_dead_letter_asked_without_point_is_detected():
    assert uncovered_asks(RABBIT_Q, RABBIT_MUST, RABBIT_REF) == ["死信", "重试"]
    problem = alignment_problem("code", RABBIT_Q, RABBIT_MUST, RABBIT_REF, "了解 RabbitMQ 消息队列")
    assert problem != ""


def test_dead_letter_with_point_passes():
    must = RABBIT_MUST[:2] + ["失败更新 FAILED 状态，重试后进入死信队列"]
    assert uncovered_asks(RABBIT_Q, must, RABBIT_REF) == []


def test_common_questions_are_not_flagged():
    cases = [
        ("请结合 ChatController.stream，说明它在这个项目里负责什么，执行过程中有哪些关键步骤，出错时怎么处理？",
         ["说明 stream 的职责", "讲清 stream 的关键步骤", "说明 stream 出错时的处理"], {"symbol": "stream", "owner": "ChatController"}),
        ("run_graph_task 负责什么？请说明它如何初始化状态、流式执行图节点并更新进度，以及异常时如何处理。",
         ["负责 LangGraph 全流程后台任务", "流式执行图节点，将完成节点名加入 done_list 供轮询", "异常时记录堆栈，设置 error 结果并标记任务失败"],
         {"symbol": "run_graph_task"}),
        ("请讲 Kafka 的核心概念（分区、消费组、offset），并对比 rabbitListenerContainerFactory 中 prefetchCount=1 与 requeueRejected 的语义，说明两者区别。",
         ["Kafka 分区、消费组、offset 的核心概念", "prefetchCount 与 requeueRejected 的含义", "Kafka 与 RabbitMQ 在消费模型上的区别"],
         {"symbol": "rabbitListenerContainerFactory", "owner": "RabbitRetryConfig"}),
        ("项目里没有找到「Kafka」的实现。请讲讲「Kafka」的核心概念，并对比 RabbitRetryConfig.rabbitListenerContainerFactory，说明两者有什么区别。",
         ["讲清「Kafka」的核心概念", "说明「Kafka」与项目实现的区别"],
         {"symbol": "rabbitListenerContainerFactory", "owner": "RabbitRetryConfig"}),
    ]
    for q, must, ref in cases:
        assert uncovered_asks(q, must, ref) == [], q


def test_question_asking_uncovered_point_is_regenerated(monkeypatch):
    idx = load_repo()
    calls = _model(monkeypatch, [
        {"question": RABBIT_Q, "must_points": RABBIT_MUST},
        {"question": RABBIT_Q, "must_points": RABBIT_MUST[:2] + ["失败时更新状态并重试，超过次数进入死信队列"]},
    ])
    q = generate_main_question(_rabbit_topic(idx), idx["files"], idx["symbols"], idx["snippets"])
    assert len(calls) == 2
    assert not q.get("rule_question")
    assert any("死信" in p for p in q["must_points"])


# ---------- 2. 得分点不留半句 ----------

def test_shorten_point_keeps_complete_clauses():
    assert shorten_point("说明 prefetchCount 与 requeueRejected 的含义") == "说明 prefetchCount 与 requeueRejected 的含义"
    long_with_clause = "说明 prefetchCount=1 的含义，以及 defaultRequeueRejected=true 时失败消息会重新入队，还要说明消费者确认机制和手动确认的区别"
    short = shorten_point(long_with_clause)
    assert short and len(short) <= 40 and long_with_clause.startswith(short)
    assert not short.endswith(("Rabbit", "在", "的"))
    # 没有分句、超过 40 字：不能硬截断成半句
    assert shorten_point("prefetchCount 与 requeueRejected 在 RabbitMQ 监听容器配置里的语义以及它们对消费失败消息处理方式的影响") == ""


def test_overlong_point_without_clause_is_regenerated(monkeypatch):
    idx = load_repo()
    bad = "prefetchCount 与 requeueRejected 在 RabbitMQ 监听容器配置里的语义以及它们对消费失败消息处理方式的影响"
    calls = _model(monkeypatch, [
        {"question": "请结合 onMessage 说明它负责什么，以及失败时如何处理。", "must_points": ["说明 onMessage 的职责", bad]},
        {"question": "请结合 onMessage 说明它负责什么，以及失败时如何处理。",
         "must_points": ["说明 onMessage 的职责", "说明 onMessage 失败时如何处理"]},
    ])
    q = generate_main_question(_rabbit_topic(idx), idx["files"], idx["symbols"], idx["snippets"])
    assert len(calls) == 2
    assert bad[:40] not in q["must_points"]
    assert all(len(p) <= 40 for p in q["must_points"])


def test_overlong_point_with_clause_is_shortened_at_clause(monkeypatch):
    idx = load_repo()
    long_point = "说明 onMessage 失败时如何处理，包括更新 FAILED 状态、按配置重新入队重试以及超过次数后的去向和日志记录方式"
    _model(monkeypatch, [{"question": "请结合 onMessage 说明它负责什么，以及失败时如何处理。",
                          "must_points": ["说明 onMessage 的职责", long_point]}])
    q = generate_main_question(_rabbit_topic(idx), idx["files"], idx["symbols"], idx["snippets"])
    point = [p for p in q["must_points"] if p.startswith("说明 onMessage 失败时")][0]
    assert point == "说明 onMessage 失败时如何处理"


def test_rule_compare_points_are_kept(monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    from app.question_gen import rule_question
    q = rule_question("compare", {"topic": "了解 Kafka"}, {"symbol": "rabbitListenerContainerFactory"})
    assert q["must_points"][1] == "说明「Kafka」与项目实现的区别"
    assert True


# ---------- 3. 题目背景显示对照说明 ----------

def test_question_context_shows_compare_note(monkeypatch):
    idx = load_repo()
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    topic = {**_rabbit_topic(idx), "topic": "熟悉 MySQL，了解索引优化", "origin_topic": "熟悉 MySQL，了解索引优化",
             "gap_status": "COVERED", "resume_evidence": "简历写明用 MySQL 存储",
             "gap_note": "简历提到用 MySQL 存储数据，代码中多处使用 JdbcTemplate；但索引优化在简历和证据中均未体现。"}
    q = generate_main_question(topic, idx["files"], idx["symbols"], idx["snippets"])
    assert "索引优化在简历和证据中均未体现" in q["context"]["note"]


def test_topics_carry_gap_note(monkeypatch):
    from app.gap import analyze_gaps
    from app.topic_plan import pick_topics
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    idx = load_repo()
    gaps = analyze_gaps([{"text": "熟悉 MySQL，了解索引优化", "category": "技能"}], "MySQL 存储", idx["files"],
                        idx["symbols"], idx["snippets"], idx["aux_texts"])
    gaps[0]["note"] = "索引优化在简历和证据中均未体现。"
    topics = pick_topics(gaps, [], idx["symbols"], snippets=idx["snippets"])
    assert topics[0]["gap_note"] == "索引优化在简历和证据中均未体现。"


# ---------- 4. 失败原因分类 ----------

def _wrapped(inner):
    try:
        try:
            raise inner
        except Exception as exc:
            raise LlmError(f"模型出题失败：{exc}") from exc
    except LlmError as outer:
        return outer


@pytest.mark.parametrize("exc,kind", [
    (LlmFatalError("模型调用被拒绝 HTTP 402（Key 无效、余额不足或无权限），不再重试"), "BALANCE"),
    (LlmFatalError("模型调用被拒绝 HTTP 401（Key 无效、余额不足或无权限），不再重试"), "AUTH"),
    (httpx.ReadTimeout("timed out"), "TIMEOUT"),
    (LlmError("模型暂时不可用 HTTP 429"), "RATE_LIMIT"),
    (LlmError("模型暂时不可用 HTTP 503"), "UNAVAILABLE"),
    (httpx.ConnectError("connection refused"), "UNAVAILABLE"),
    (LlmError("模型没有返回合法 JSON"), "BAD_OUTPUT"),
    (LlmError("模型输出达到 max_tokens 被截断"), "BAD_OUTPUT"),
])
def test_failure_classification(exc, kind):
    assert classify_failure(_wrapped(exc)) == kind
    assert classify_failure(exc) == kind


def test_failure_messages_do_not_leak_details():
    for text in FAILURE_MESSAGES.values():
        assert "sk-" not in text and "Traceback" not in text and "HTTP" not in text


def test_snapshot_exposes_failure_kind_only(tmp_path, monkeypatch):
    from app import runtime
    monkeypatch.setattr(config.settings, "event_path", str(tmp_path / "events.sqlite"))
    monkeypatch.setattr(config.settings, "checkpoint_path", str(tmp_path / "ckpt.sqlite"))
    runtime.save_meta("t-fail", {"status": "FAILED", "error_kind": "BALANCE", "error": "raw sk-should-not-show"})
    snap = runtime.snapshot("t-fail")
    assert snap["failure"]["kind"] == "BALANCE"
    assert "余额不足" in snap["failure"]["message"]
    assert "sk-" not in str(snap)
