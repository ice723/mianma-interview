"""对照回归：程序先从索引和源码里找证据，模型只能在证据上判断。

被测仓库是 zhiqi-kb-pro：backend 是 Spring Boot（JdbcTemplate 访问 MySQL、RabbitMQ、Redis），
ai-engine 是 Python/FastAPI。仓库里没有 Kafka。
"""
from app import config
from app.gap import analyze_gaps
from tests.r2_helpers import load_repo

RESUME = "虚构测试简历：使用 Spring Boot 开发登录和问答接口，MySQL 存储知识库和文档信息，RabbitMQ 异步处理文档解析，使用向量检索实现 RAG 问答。"


def _gaps(monkeypatch, reqs, resume=RESUME):
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    idx = load_repo()
    items = [{"text": r, "category": "技能"} for r in reqs]
    return {g["requirement"]: g for g in analyze_gaps(items, resume, idx["files"], idx["symbols"], idx["snippets"])}


def _files(gap):
    return [e.get("file") for e in gap.get("code_evidence") or []]


def test_mysql_usage_is_found(monkeypatch):
    g = _gaps(monkeypatch, ["熟悉 MySQL，了解索引优化"])["熟悉 MySQL，了解索引优化"]
    assert g["code_hit"], g
    assert g["status"] == "COVERED", g


def test_redis_usage_is_found(monkeypatch):
    g = _gaps(monkeypatch, ["了解 Redis 缓存"])["了解 Redis 缓存"]
    assert g["code_hit"], g
    assert g["status"] == "CODE_ONLY", g


def test_spring_evidence_prefers_business_code(monkeypatch):
    g = _gaps(monkeypatch, ["熟悉 Java、Spring Boot，能独立开发 REST 接口"])["熟悉 Java、Spring Boot，能独立开发 REST 接口"]
    assert g["status"] == "COVERED", g
    assert not any("ZhiqiApplication" in f for f in _files(g)), g


def test_kafka_absent_stays_missing(monkeypatch):
    g = _gaps(monkeypatch, ["了解 Kafka"])["了解 Kafka"]
    assert not g["code_hit"], g
    assert g["status"] == "MISSING", g


def test_absent_technologies_are_not_found(monkeypatch):
    reqs = ["熟悉 Elasticsearch 全文检索", "了解 Kubernetes 部署", "熟悉 MongoDB", "了解 gRPC"]
    gaps = _gaps(monkeypatch, reqs, resume="简历没有提到这些。")
    for r in reqs[:3] + reqs[3:]:
        # MongoDB 在 ai-engine 里确实使用了（mongo_history_utils），这里只检查另外三项
        if r == "熟悉 MongoDB":
            continue
        assert not gaps[r]["code_hit"], gaps[r]


def _fixture(tmp_path, files):
    for rel, text in files.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    from app.index_build import build_index
    return build_index(tmp_path)


POM_KAFKA = """<project><dependencies><dependency>
<artifactId>spring-kafka</artifactId>
</dependency></dependencies></project>
"""
JAVA_PLAIN = """package a;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class HelloController {
    public String hello() {
        return "hi";
    }
}
"""


def test_dependency_only_is_not_implemented(tmp_path, monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    idx = _fixture(tmp_path, {"pom.xml": POM_KAFKA, "src/HelloController.java": JAVA_PLAIN})
    g = analyze_gaps([{"text": "了解 Kafka", "category": "技能"}], "用过 Kafka。", idx["files"], idx["symbols"],
                     idx["snippets"], idx["aux_texts"])[0]
    assert g["code_level"] == "declared_only", g
    assert not g["code_hit"], g
    assert g["status"] == "RESUME_ONLY", g
    assert "声明" in g["note"] and "不能算已实现" in g["note"], g


def test_dependency_with_usage_is_implemented(tmp_path, monkeypatch):
    monkeypatch.setattr(config.settings, "llm_mode", "mock")
    java = JAVA_PLAIN.replace("import org.springframework", "import org.springframework.kafka.core.KafkaTemplate;\nimport org.springframework")
    idx = _fixture(tmp_path, {"pom.xml": POM_KAFKA, "src/HelloController.java": java})
    g = analyze_gaps([{"text": "了解 Kafka", "category": "技能"}], "", idx["files"], idx["symbols"],
                     idx["snippets"], idx["aux_texts"])[0]
    assert g["code_level"] == "used", g
    assert g["status"] == "CODE_ONLY", g


def test_model_cannot_deny_program_evidence(monkeypatch):
    """真实模式下模型说“代码里没有”，但程序找到了使用证据，结果仍按程序证据。"""
    import app.gap as gap
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(gap, "chat_json", lambda *a, **k: {
        "resume_hit": True, "resume_evidence": "简历写了", "code_hit": False, "code_evidence": [],
        "status": "RESUME_ONLY", "note": "索引里没有找到 Java 代码"})
    idx = load_repo()
    reqs = [{"text": t, "category": "技能"} for t in ["熟悉 Java、Spring Boot，能独立开发 REST 接口", "了解 RabbitMQ 消息队列", "了解 Kafka"]]
    gaps = {g["requirement"]: g for g in analyze_gaps(reqs, RESUME, idx["files"], idx["symbols"], idx["snippets"], idx["aux_texts"])}
    assert gaps["熟悉 Java、Spring Boot，能独立开发 REST 接口"]["status"] == "COVERED"
    assert gaps["了解 RabbitMQ 消息队列"]["status"] == "COVERED"
    # 反过来：模型说有，程序没找到，也不能判成有
    assert gaps["了解 Kafka"]["status"] in {"RESUME_ONLY", "MISSING"}


def test_model_cannot_invent_absent_technology(monkeypatch):
    import app.gap as gap
    monkeypatch.setattr(config.settings, "llm_mode", "openai")
    monkeypatch.setattr(gap, "chat_json", lambda *a, **k: {
        "resume_hit": False, "resume_evidence": "", "code_hit": True,
        "code_evidence": [{"file": "backend/src/main/java/cn/zhiqi/kb/RabbitConfig.java", "start": 17, "end": 70, "symbol": "RabbitConfig"}],
        "status": "CODE_ONLY", "note": "有 Kafka"})
    idx = load_repo()
    g = analyze_gaps([{"text": "了解 Kafka", "category": "技能"}], "", idx["files"], idx["symbols"], idx["snippets"], idx["aux_texts"])[0]
    assert not g["code_hit"] and g["status"] == "MISSING", g
    assert g["code_evidence"] == []
