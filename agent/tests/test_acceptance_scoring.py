"""真实整场验收发现的评分问题：场景对比追问被误判 0 分、部分回答被算作讲到了限流；追问出现“。。”。"""

from app.answer_guard import enforce_answer_evidence, missing_named_detail, scenario_point_covered
from app.followup import build_followup

TURN3_POINT = "提到两者适用场景的不同"
TURN3_ANSWER = ("适用场景上，RabbitMQ 适合任务分发这类场景，比如我们项目里上传文档后发一条入库消息，由消费者异步解析，处理完确认就结束，失败可以重新入队。"
                "Kafka 更适合日志收集、埋点、流式处理这类消息量大、而且需要保留一段时间、多个下游各自重复读取的场景。")
TURN4_POINT = "鉴权失败返回 401，限流失败返回 429 并写提示。"
TURN4_ANSWER = ("doFilterInternal 是每个请求都会经过的过滤器，负责链路追踪和登录校验。它先从请求头里拿 traceId，没有就生成一个，放进 TraceContext，也写到响应头里。"
                "然后看路径，不是 /api/ 开头的，或者是登录、健康检查，就直接放行。其他请求要带 Bearer 开头的 Authorization，没有就返回 401，JWT 解析失败也返回 401。"
                "后面的部分我记不太清了，大概是解析出用户信息后继续往后走。")


def test_scenario_followup_answer_counts_as_covered():
    q = {"question": "请补充说明：结合 RabbitRetryConfig.rabbitListenerContainerFactory，提到两者适用场景的不同。",
         "question_kind": "missing_impl", "code_refs": [{"file": "a.java", "symbol": "rabbitListenerContainerFactory"}]}
    raw = {"covered_points": [], "missed_points": [TURN3_POINT], "incorrect_claims": []}
    out = enforce_answer_evidence(q, TURN3_ANSWER, raw, {})
    assert TURN3_POINT in out["covered_points"]


def test_vague_scenario_answer_is_not_rescued():
    assert not scenario_point_covered(TURN3_POINT, "两者差不多，具体场景我不太清楚。")
    assert not scenario_point_covered("讲清 Kafka 的核心概念", TURN3_ANSWER)


def test_rate_limit_point_not_covered_when_answer_never_mentions_it():
    q = {"question": "ApiAuthFilter.doFilterInternal 负责什么？", "question_kind": "code",
         "code_refs": [{"file": "ApiAuthFilter.java", "symbol": "doFilterInternal"}]}
    raw = {"covered_points": [TURN4_POINT, "白名单路径直接放行，不校验令牌。"], "missed_points": [], "incorrect_claims": []}
    out = enforce_answer_evidence(q, TURN4_ANSWER, raw, {})
    assert TURN4_POINT in out["missed_points"]
    assert TURN4_POINT not in out["covered_points"]
    assert "白名单路径直接放行，不校验令牌。" in out["covered_points"]


def test_rate_limit_point_kept_when_answer_mentions_429():
    assert not missing_named_detail(TURN4_POINT, "超过次数就返回 429，提示请求过于频繁")
    assert missing_named_detail(TURN4_POINT, TURN4_ANSWER)


def test_followup_has_no_double_period():
    parent = {"must_points": [], "code_refs": [{"file": "a.java", "symbol": "stream", "owner": "ChatController"}]}
    f = build_followup(parent, ["解析 JWT 后注入用户、租户、角色等请求头。", "finally 中释放锁并清理上下文。"], 1)
    assert "。。" not in f["question"], f["question"]
    assert f["question"].endswith("。")
