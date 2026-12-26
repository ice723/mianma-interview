"""常规面试：自我介绍、技术基础、项目经历、HR/行为题。关联仓库时只在项目深挖插入少量代码题。"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from app.config import settings
from app.llm import LlmError, Usage, chat_json
from app.prompts import DATA_RULE, REGULAR_QUESTION_SYSTEM, wrap
from app.question_gen import clean_points, generate_main_question
from app.schema import check_question
from app.topic_plan import pick_topics


TYPE_LABELS = {
    "COMPREHENSIVE": "综合",
    "TECH": "技术",
    "PROJECT": "项目深挖",
    "HR": "HR",
}

DIFFICULTY_LABELS = {
    "INTERN": "实习",
    "CAMPUS": "校招",
}


def plan_regular_topics(interview_type: str, difficulty: str, max_topics: int,
                        jd_text: str, resume_text: str, gaps: List[Dict[str, Any]],
                        weak_points: List[Dict[str, Any]], symbols: List[Dict[str, Any]],
                        snippets: Dict[str, str], use_repo: bool) -> List[Dict[str, Any]]:
    kind = (interview_type or "COMPREHENSIVE").upper()
    limit = max(3, min(int(max_topics or 6), 10))
    topics: List[Dict[str, Any]] = []
    topics.append(_topic("自我介绍", "INTRO", "请做一个一分钟左右的自我介绍，包括背景、技能和求职方向。"))

    jd_bits = _jd_bits(jd_text, gaps)
    resume_bits = _resume_bits(resume_text)

    if kind in {"COMPREHENSIVE", "TECH"}:
        tech_n = 2 if kind == "COMPREHENSIVE" else 3
        for item in jd_bits[:tech_n]:
            topics.append(_topic("技术基础：" + item, "TECH",
                                 _tech_question(item, difficulty)))
    if kind in {"COMPREHENSIVE", "TECH", "PROJECT"}:
        project_n = 2 if kind != "PROJECT" else 3
        source = resume_bits or ["简历上的项目"]
        seen_names = set()
        for item in source:
            if len([t for t in topics if t.get("stage") == "PROJECT"]) >= project_n:
                break
            name = _project_topic_name(item)
            if name in seen_names:
                continue
            seen_names.add(name)
            topic = _topic("项目经历：" + name, "PROJECT", _project_question(name, difficulty))
            topic["resume_line"] = item
            topics.append(topic)
        if use_repo and symbols:
            code_topics = pick_topics(gaps or [], weak_points or [], symbols, snippets=snippets or {})
            # 缺少实际文件的岗位要求仍可出技术题，但不能标为代码题。
            code_topics = [t for t in code_topics if (t.get("code_ref") or {}).get("file") in (snippets or {})]
            inserted = 0
            for code in code_topics:
                if inserted >= 2:
                    break
                # 复习主题由下面的薄弱点插入统一处理，避免同一薄弱点出两道题
                if str(code.get("topic") or "").startswith("复习："):
                    continue
                topics.append({
                    **code,
                    "stage": "PROJECT",
                    "question_kind": "code",
                    "topic": "项目深挖：" + str(code.get("topic") or "代码对照"),
                })
                inserted += 1
    if kind in {"COMPREHENSIVE", "HR"}:
        hr_n = 2 if kind == "COMPREHENSIVE" else 3
        hr_bank = [
            "请讲一次你和同学意见不一致、最后怎么推进下去的经历。",
            "如果实习任务和课程冲突，你会怎么安排优先级？",
            "请讲一次你把一件事做完并复盘改进的经历。",
        ]
        if difficulty == "CAMPUS":
            hr_bank[0] = "请讲一次你在团队里承担协调或推动进度的经历，结果如何。"
        for text in hr_bank[:hr_n]:
            topics.append(_topic("HR / 行为", "HR", text))

    # 薄弱点优先插在技术或项目之后；代码题的薄弱点仍按代码题复习，归在项目深挖下
    reviews = 0
    for weak in weak_points or []:
        if kind == "HR" or reviews >= 2:
            break
        point = str(weak.get("point_text") or "").strip()
        if not point:
            continue
        name = str(weak.get("topic") or "薄弱点")
        ref = weak.get("code_ref") or {}
        hint = "上一场没讲清：「" + point + "」。请再说明这一点。"
        is_code = ref.get("question_kind") == "code" or bool(ref.get("file"))
        if is_code and not (use_repo and symbols and ref.get("file") in (snippets or {})):
            continue
        if name.startswith("HR") or name == "自我介绍":
            continue
        if kind == "PROJECT" and not (is_code or name.startswith("项目")):
            continue
        reviews += 1
        if is_code:
            topics.insert(2, {
                "topic": "复习：" + name,
                "origin_topic": name.replace("复习：", ""),
                "stage": "PROJECT",
                "question_kind": "code",
                "code_ref": {k: ref[k] for k in ("file", "start", "end", "symbol", "owner") if k in ref},
                "weak_point": point,
                "weak_points": [point],
                "hint": hint,
                "requirement": name,
            })
        else:
            topics.insert(2, _topic("复习：" + name, "PROJECT" if name.startswith("项目") else "TECH", hint))

    # 超过主题上限时按优先级保留：自我介绍、一个技术、一个项目、一个代码题（关联仓库时）、HR。
    # 这样默认轮数下 HR 环节和代码对照题都能轮到，其余主题按原顺序补足。
    if len(topics) > limit:
        tech = [t for t in topics if t.get("stage") == "TECH"]
        proj = [t for t in topics if t.get("stage") == "PROJECT" and t.get("question_kind") != "code"]
        code = [t for t in topics if t.get("question_kind") == "code"]
        hr = [t for t in topics if t.get("stage") == "HR"]
        priority = topics[:1] + tech[:1] + proj[:1] + code[:1] + hr[:2]
        if limit == 4 and hr and code:
            priority = topics[:1] + tech[:1] + code[:1] + hr[:1]
        keep = list(priority)
        for t in topics:
            if len(keep) >= limit:
                break
            if t not in keep:
                keep.append(t)
        topics = [t for t in topics if t in keep]
    return topics[:limit]


def generate_regular_question(topic: Dict[str, Any], files: List[Dict[str, Any]],
                              symbols: List[Dict[str, Any]], snippets: Dict[str, str],
                              jd_text: str, resume_text: str, difficulty: str) -> Dict[str, Any]:
    if topic.get("question_kind") == "code" or topic.get("code_ref"):
        question = generate_main_question(topic, files, symbols, snippets)
        question["question_kind"] = "code"
        question["stage"] = topic.get("stage") or "PROJECT"
        question["reference_answer"] = _code_reference(question)
        question["code_check"] = True
        return question

    draft = _rule_question(topic, difficulty)
    if not settings.use_mock:
        try:
            parsed = chat_json([
                {"role": "system", "content": REGULAR_QUESTION_SYSTEM},
                {"role": "user", "content": "\n".join([
                    DATA_RULE,
                    wrap("STAGE", str(topic.get("stage") or "")),
                    wrap("DIFFICULTY", difficulty or "INTERN"),
                    wrap("JD", (jd_text or "")[:3000]),
                    wrap("RESUME", (resume_text or "")[:3000]),
                    wrap("TOPIC", str(topic.get("topic") or "")),
                    wrap("HINT", str(topic.get("hint") or "")),
                ])},
            ], Usage(), checker=check_question)
            question_text = str(parsed.get("question") or "").strip()
            if 8 <= len(question_text) <= 120:
                draft["question"] = question_text
            # 得分点按完整分句收短，不在字数处硬截断
            must = clean_points(parsed.get("must_points"), 3)
            good = clean_points(parsed.get("good_points"), 2)
            if must:
                draft["must_points"] = must
            if good:
                draft["good_points"] = good
            ref = str(parsed.get("reference_answer") or "").strip()
            if ref:
                draft["reference_answer"] = _shorten_reference(ref, 400)
        except LlmError:
            raise
    draft["topic"] = topic.get("topic")
    draft["origin_topic"] = topic.get("origin_topic") or topic.get("topic")
    draft["stage"] = topic.get("stage")
    draft["question_kind"] = topic.get("question_kind") or "regular"
    draft["code_refs"] = []
    draft["snippet"] = ""
    draft["code_check"] = False
    draft["context"] = {
        "requirement": topic.get("requirement") or "",
        "resume": str(topic.get("resume_line") or "")[:120],
        "stage": {"INTRO": "自我介绍", "TECH": "技术基础", "PROJECT": "项目经历", "HR": "HR / 行为"}.get(
            str(topic.get("stage") or ""), topic.get("stage") or ""),
    }
    return draft


def skipped_evaluation(question: Dict[str, Any]) -> Dict[str, Any]:
    missed = list(question.get("must_points") or []) + list(question.get("good_points") or [])
    return {
        "status": "SCORED",
        "score": 0.0,
        "grade": "未掌握",
        "covered_points": [],
        "missed_points": missed,
        "incorrect_claims": [],
        "unknown_identifiers": [],
        "comment": "本题已跳过，按未作答记录。",
        "missed_rubric_points": list(question.get("must_points") or []),
        "skipped": True,
    }


def dimension_scores(questions: List[Dict[str, Any]], evaluations: List[Dict[str, Any]]) -> Dict[str, Any]:
    by_turn = {q.get("turn_no"): q for q in questions}
    buckets = {
        "technical": [],
        "expression": [],
        "project": [],
        "jobMatch": [],
    }
    for item in evaluations:
        if item.get("status") != "SCORED" or item.get("score") is None:
            continue
        score = float(item["score"])
        question = by_turn.get(item.get("turn_no")) or {}
        kind = str(question.get("question_kind") or question.get("stage") or "")
        stage = str(question.get("stage") or "")
        expression = item.get("expression_score")
        if type(expression) in (int, float) and 0 <= expression <= 10:
            buckets["expression"].append(expression)
        if kind == "code" or stage == "TECH" or "技术" in str(question.get("topic") or ""):
            buckets["technical"].append(score)
        if stage == "PROJECT" or kind == "code" or "项目" in str(question.get("topic") or ""):
            buckets["project"].append(score)
        if kind == "code" or stage in {"TECH", "PROJECT"}:
            buckets["jobMatch"].append(score)
    def avg(values: List[float]) -> float | None:
        if not values:
            return None
        return round(sum(values) / len(values), 1)
    return {
        "technical": avg(buckets["technical"]),
        "expression": avg(buckets["expression"]),
        "project": avg(buckets["project"]),
        "jobMatch": avg(buckets["jobMatch"]),
        "method": "rubric-v2",
        "labels": {
            "technical": "技术正确性",
            "expression": "表达结构",
            "project": "项目理解",
            "jobMatch": "岗位匹配",
        },
    }


def _topic(name: str, stage: str, hint: str) -> Dict[str, Any]:
    return {
        "topic": name,
        "origin_topic": name,
        "stage": stage,
        "question_kind": "regular",
        "hint": hint,
        "requirement": name,
    }


def _jd_bits(jd_text: str, gaps: List[Dict[str, Any]]) -> List[str]:
    items = []
    for gap in gaps or []:
        text = str(gap.get("requirement") or "").strip()
        if text and text not in items:
            items.append(text)
    if items:
        return items
    for raw in (jd_text or "").replace("。", "\n").splitlines():
        line = raw.strip()
        if len(line) >= 4 and line not in items:
            items.append(line)
    return items or ["岗位相关的技术基础"]


# 姓名、电话、邮箱、求职意向等联系信息行不是项目经历，不能拿来当主题名
CONTACT_LINE_RE = re.compile(
    r"(1[3-9]\d{9}|\d{7,}|[\w.+-]+@[\w-]+\.[\w.]+|电话|手机|邮箱|微信|QQ|求职意向|出生|性别|年龄|政治面貌|籍贯|到岗|出勤)"
)
PROJECT_LINE_KEYS = ("项目", "系统", "平台", "知识库", "负责", "实现", "开发", "搭建", "实习", "经历", "比赛", "实践", "做过")
# “项目背景：……”“技术栈：……”这类明细行不是项目标题
DETAIL_LABEL_RE = re.compile(
    r"^(项目背景|服务拆分|技术栈|异步入库|权限与删除|检索与拒答|测试与部署|安全与报错|面试流程|出题与评分|三方对照|原项目|背景|拆分|测试|部署|流程|安全|报错)"
)


def _resume_bits(resume_text: str) -> List[str]:
    items = []
    for raw in (resume_text or "").replace("。", "\n").splitlines():
        line = raw.strip().lstrip("▪•·-* ").strip()
        if len(line) < 8 or CONTACT_LINE_RE.search(line):
            continue
        if "http" in line or "GitHub" in line or "在线体验" in line:
            continue
        if "：" in line[:12] or ":" in line[:12]:
            continue
        head = re.split(r"[，,。；;：:（(·]", line)[0].strip()
        if DETAIL_LABEL_RE.match(head):
            continue
        if not any(k in line for k in PROJECT_LINE_KEYS):
            continue
        if line not in items:
            items.append(line[:60])
    return items


def _project_topic_name(line: str) -> str:
    """主题名取简历行的第一个分句（项目名常在“·”前），不在字数处硬截断。"""
    head = re.split(r"[，,。；;：:（(·]", line)[0].strip()
    head = re.sub(r"^(项目经历|项目经验|实习经历|工作经历|项目)\s*[：:]?\s*", "", head)
    if len(head) <= 20:
        return head or "简历上的项目"
    kept = ""
    for word in head.split():
        candidate = (kept + " " + word).strip()
        if len(candidate) > 20:
            break
        kept = candidate
    return kept or head[:20]


def _shorten_reference(text: str, limit: int) -> str:
    """参考回答超长时只保留开头若干个完整句子，不在句子中间硬截断。"""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    kept = ""
    for sentence in re.split(r"(?<=[。！？!?])", text):
        if not sentence:
            continue
        if kept and len(kept) + len(sentence) > limit:
            break
        kept += sentence
        if len(kept) >= limit:
            break
    return kept or text[:limit]


def _tech_question(item: str, difficulty: str) -> str:
    if difficulty == "CAMPUS":
        return "请结合岗位要求，说明「" + item[:24] + "」的原理、适用场景和常见问题。"
    return "请用自己的话解释「" + item[:24] + "」，并举一个你会怎么用的例子。"


def _project_question(item: str, difficulty: str) -> str:
    if difficulty == "CAMPUS":
        return "请围绕「" + item[:24] + "」讲清你负责的部分、关键实现和遇到的问题。"
    return "请介绍「" + item[:24] + "」里你具体做了什么，以及为什么这样做。"


def _rule_question(topic: Dict[str, Any], difficulty: str) -> Dict[str, Any]:
    hint = str(topic.get("hint") or "请回答当前问题。")
    stage = topic.get("stage")
    if stage == "INTRO":
        must = ["说明自己的背景或身份", "提到与岗位相关的技能或项目"]
        good = ["表达有顺序，先背景后方向"]
        reference = "先说学校或实习背景，再点出和岗位相关的技能与项目，最后说明为什么适合这个岗位。"
    elif stage == "HR":
        must = ["讲清具体情境", "说明自己采取的行动和结果"]
        good = ["有反思或下次会怎么改进"]
        reference = "按情境、任务、行动、结果来讲，并补一句自己学到了什么。"
    elif stage == "PROJECT":
        must = ["说明自己负责的部分", "讲清关键步骤或技术选择"]
        good = ["提到结果、问题或改进"]
        reference = "先交代项目目标，再讲自己负责的模块、怎么实现、遇到什么问题以及结果。"
    else:
        must = ["给出基本概念或做法", "能联系岗位或项目中的用法"]
        good = ["提到适用边界或常见问题"]
        reference = "先给出准确定义或步骤，再结合项目说明怎么用，以及什么情况下不适用。"
    if difficulty == "CAMPUS" and stage == "TECH":
        must.append("能讲到原理或常见问题")
    return {
        "question": hint[:120],
        "must_points": must[:3],
        "good_points": good[:2],
        "red_flags": ["只重复题目", "没有具体内容"],
        "reference_answer": reference,
        "is_followup": False,
    }


def _code_reference(question: Dict[str, Any]) -> str:
    refs = question.get("code_refs") or []
    points = "；".join(question.get("must_points") or [])
    if refs:
        ref = refs[0]
        return ("结合 " + str(ref.get("file") or "") + " 中的 "
                + str(ref.get("symbol") or "相关代码") + " 说明：" + (points or "职责、步骤和结果。"))
    return points or "结合项目代码说明职责和实现。"
