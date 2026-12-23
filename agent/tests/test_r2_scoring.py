"""评分回归：编造类名最高只能是薄弱；真实框架类名不误判；正确、口语化回答不因说法不同得 0 分。"""
from pathlib import Path

from app.interview_logic import evaluate_answer
from tests.r2_helpers import load_repo

Q = {"question": "请打开 `backend/src/main/java/cn/zhiqi/kb/ChatController.java` 第 78-170 行，讲解 `stream` 在项目里负责什么，一次调用会经过哪些步骤。",
     "topic": "熟悉 Java、Spring Boot，能独立开发 REST 接口", "question_kind": "code",
     "code_refs": [{"file": "backend/src/main/java/cn/zhiqi/kb/ChatController.java", "start": 78, "end": 170, "symbol": "stream", "owner": "ChatController"}],
     "must_points": ["说明 stream 的职责", "结合引用行号讲清主要步骤"], "good_points": ["提到失败处理或边界情况"]}

CORRECT = "stream 是问答的流式接口。先用 assertSessionOwner 校验会话属于当前用户，再调用 ragClient 请求 Python 引擎，把返回的 SSE 事件逐条转发给前端，最后保存回答；如果引擎出错就发送 error 事件。"
COLLOQUIAL = "嗯这个 stream 啊，就是前端问问题以后，后端开一个 SSE 把回答一点点推回去。它先看看这个会话是不是你自己的，不是就报错，然后去调用 ragClient 找 Python 那边要答案，一边收到一边转给前端，出错的话就推一个 error 事件。"
VAGUE = "这个方法挺重要的，主要就是处理请求，具体流程就是一步一步往下执行，平时我都会注意这些。"
FABRICATED = "stream 的输入先交给 StreamGuardProxy 校验，然后由 AnswerPipelineManager 统一调度，失败时由 RetryRollbackService 自动回滚，这些都在项目里实现了。"
FRAMEWORK = "stream 返回的是 SseEmitter，Spring MVC 会把它的事件写到响应里。方法里先校验会话归属，再调用 ragClient 请求引擎，把事件逐条发送，出错时通过 completeWithError 结束。"


def _grade(answer, q=None):
    idx = load_repo()
    return evaluate_answer(q or Q, answer, idx["symbols"], idx["snippets"])


def test_fabricated_class_names_are_at_most_weak():
    r = _grade(FABRICATED)
    assert r["score"] < 6, r
    assert r["grade"] in {"薄弱", "未掌握"}, r


def test_framework_class_names_are_not_treated_as_fabricated():
    r = _grade(FRAMEWORK)
    assert r["unknown_identifiers"] == [], r
    assert r["score"] >= 6, r


def test_correct_and_colloquial_answers_score_well():
    assert _grade(CORRECT)["score"] >= 8
    assert _grade(COLLOQUIAL)["score"] >= 8


def test_vague_answer_scores_low():
    assert _grade(VAGUE)["score"] < 4


def test_previous_zero_score_followup_with_framework_names():
    """上一轮会话 24 第 3 轮：追问 @SpringBootApplication 的组成和 SpringApplication.run 的返回值，回答具体正确却得 0 分。"""
    q = {"question": "请具体说说 `@SpringBootApplication` 这个注解本身由哪几个注解组合而成，每个分别解决什么问题？另外 `main` 方法里调用的 `SpringApplication.run(...)` 返回的是什么对象？",
         "topic": "熟悉 Java、Spring Boot，能独立开发 REST 接口", "question_kind": "code", "is_followup": True,
         "code_refs": [{"file": "backend/src/main/java/cn/zhiqi/ZhiqiApplication.java", "start": 15, "end": 24, "symbol": "ZhiqiApplication", "owner": ""}],
         "must_points": ["说明 ZhiqiApplication 的职责", "结合引用代码说明关键步骤"], "good_points": ["提到失败处理或边界情况"]}
    a = ("@SpringBootApplication 是组合注解，主要包括 @SpringBootConfiguration（本身是 @Configuration，表明这是配置类）、"
         "@EnableAutoConfiguration（按依赖自动装配，比如有 spring-boot-starter-web 就自动配置内嵌 Tomcat 和 Spring MVC）和 "
         "@ComponentScan（扫描本类所在包 cn.zhiqi 及其子包下的 @Component、@Controller、@Service 等）。main 方法调用 "
         "SpringApplication.run(ZhiqiApplication.class, args)，它会创建 Spring 容器、加载自动配置、启动内嵌服务器，返回的是 "
         "ConfigurableApplicationContext，也就是应用上下文。")
    r = _grade(a, q)
    assert r["score"] >= 6, r
