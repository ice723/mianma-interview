"""评分抗糊弄回归：换词复述题目、原样贴代码片段、只含通用步骤词的泛泛回答，都不能判为掌握；
具体且正确的简短回答和口语化回答不能被误判为低分。"""

from app.interview_logic import evaluate_answer

SNIPPET = """def query(req: QueryRequest):
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="问题不能为空")
    if not req.tenant_id or not req.kb_ids:
        raise HTTPException(status_code=400, detail="缺少租户或知识库权限范围")
    seed_history(req.session_id, req.history)
    workflow = get_query_workflow()
    for event in workflow.run(init_state, stream=True):
        pass
    push_to_session(req.session_id, SSEEvent.FINAL, {"answer": final_state.get("answer")})
    return StreamingResponse(event_stream(), media_type="text/event-stream")
"""
LINES = ["# 头部"] * 178 + SNIPPET.splitlines()

QUESTION = {
    "question": "请打开 `ai-engine/web/api/rag_app.py` 第 179-190 行，讲解 `query` 在项目里负责什么，一次调用会经过哪些步骤。",
    "topic": "熟悉 Python、FastAPI",
    "question_kind": "code",
    "code_refs": [{"file": "ai-engine/web/api/rag_app.py", "start": 179, "end": 190, "symbol": "query", "owner": ""}],
    "must_points": ["说明 query 的职责", "结合引用行号讲清主要步骤"],
    "good_points": ["提到失败处理或边界情况"],
}
SYMBOLS = [{"file_path": "ai-engine/web/api/rag_app.py", "symbol_kind": "方法", "symbol_name": "query",
            "start_line": 179, "end_line": 190, "language": "python"}]
SNIPPETS = {"ai-engine/web/api/rag_app.py": "\n".join(LINES)}


def _grade(answer):
    return evaluate_answer(QUESTION, answer, SYMBOLS, SNIPPETS)


def test_paraphrased_question_is_not_mastery():
    r = _grade("请讲解一下 query 这个函数在项目里面是负责做什么的，以及一次调用从开始到结束会经过哪一些步骤。")
    assert r["score"] < 6, r


def test_pasted_code_snippet_is_not_mastery():
    pasted = "\n".join(f"{i}|{LINES[i - 1]}" for i in range(179, len(LINES) + 1))
    r = _grade(pasted)
    assert r["score"] < 6, r
    r2 = _grade(SNIPPET)
    assert r2["score"] < 6, r2


def test_generic_steps_without_code_detail_is_not_mastery():
    r = _grade("这个方法负责把请求里的问题取出来，先校验参数，然后调用检索服务，把结果组装成回答返回给前端；如果检索失败就抛出异常并记录日志。")
    assert r["score"] < 8, r


def test_short_correct_answer_keeps_score():
    r = _grade("query 是内部问答接口。先检查问题和租户、知识库范围是否为空，为空就返回 400；然后运行查询工作流，最后以 SSE 流式方式返回答案。")
    assert r["score"] >= 8, r


def test_colloquial_correct_answer_keeps_score():
    r = _grade("嗯，这个 query 啊，就是后端给 Java 那边调用的问答接口。进来以后它先看看问题是不是空的，再看看有没有带租户和知识库，没带就直接报 400。然后呢它会跑查询的工作流，一边生成一边把结果推回去。要是中间出错了，就会推一个错误事件。")
    assert r["score"] >= 8, r
