"""评分前先去掉题干和引用位置的重复内容，再判断回答有没有新的代码说明。

mock 规则评分和真实模型评分都走这里。只复述题目、只点名类名或文件行号，不能算覆盖得分点。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

FILLER_PHRASES = [
    "这个符号负责对应步骤",
    "先校验再调用",
    "失败时返回错误",
    "这个功能挺重要的",
    "我平时都会注意代码质量",
    "具体细节记不太清了",
    "这块我了解过",
    "整体思路都清楚",
    "细节暂时记不太清",
    "负责对应步骤",
]

BEHAVIOR_CUES = [
    "负责把", "用来", "用于", "作用是", "取出", "组装", "写出", "推送", "写入",
    "读取", "校验", "封装", "遍历", "过滤", "拼接", "转换", "保存", "加载",
    "调用", "返回", "抛出", "等待", "队列", "事件", "步骤", "先", "然后", "接着",
]
# 提问句式：换几个词把题目再说一遍，仍然是在提问，不是在回答
QUESTION_CUES = [
    "请讲解", "请说明", "请介绍", "请打开", "请结合", "讲解一下", "什么", "哪些", "如何", "怎么", "吗", "？", "?",
]

WHERE_CUES = ["实习", "课程", "项目", "公司", "仓库", "本地", "学校", "没有做过", "没做过", "在"]
DEPTH_CUES = ["实现", "配置", "调用", "负责", "只了解", "跟过", "写过", "调试", "程度", "完成"]
FAIL_CUES = ["失败", "异常", "为空", "超时", "错误", "边界", "中断"]

# 叙述题（自我介绍、技术基础、项目经历、HR 行为）不要求出现代码动作词。
# 回答里出现这些叙述性词语之一，就说明有实际内容，不是空话。
NARRATIVE_CUES = [
    "学校", "学院", "大学", "专业", "学生", "年级", "学历", "本科", "硕士",
    "技能", "技术", "方向", "岗位", "熟悉", "掌握", "做过", "学习", "课程",
    "比赛", "实践", "经历", "希望", "目标", "规划", "团队", "同学", "老师",
    "结果", "改进", "复盘", "沟通", "协调", "因为", "所以", "原理", "概念",
    "场景", "适用", "区别", "例子", "比如", "例如", "当时", "后来", "最后",
]


def is_code_question(question: Dict[str, Any]) -> bool:
    """代码题和缺失实现题才按代码行为核对；常规叙述题走另一套判断。"""
    return bool(question.get("code_refs")) or question.get("question_kind") in {"code", "missing_impl"}


def residual_answer(question: Dict[str, Any], answer: str) -> str:
    text = answer or ""
    stem = question.get("question") or ""
    if stem:
        text = text.replace(stem, " ")
    for ref in question.get("code_refs") or []:
        for key in ("file", "symbol", "owner"):
            value = str(ref.get(key) or "")
            if value:
                text = text.replace(value, " ")
        start = ref.get("start")
        end = ref.get("end")
        if start and end:
            text = re.sub(rf"{start}\s*[-~到至]\s*{end}", " ", text)
    text = re.sub(r"`[^`]+`", " ", text)
    text = re.sub(r"[\w./\\-]+\.(?:java|py)", " ", text)
    text = re.sub(r"第\s*\d+\s*[-到至]\s*\d+\s*行", " ", text)
    for phrase in FILLER_PHRASES:
        text = text.replace(phrase, " ")
    return " ".join(text.split())


def looks_like_question(residual: str) -> bool:
    """整段都是提问句式，说明只是把题目换个说法，不是在回答。"""
    sentences = [x for x in re.split(r"[。！!；;\n]", residual or "") if x.strip()]
    if not sentences:
        return False
    return all(_has_any(x, QUESTION_CUES) for x in sentences)


def looks_like_pasted_code(answer: str, snippets) -> bool:
    """回答基本是把界面上的代码片段原样贴回来：大部分非空行都能在源码里找到。"""
    lines = []
    for raw in (answer or "").splitlines():
        line = re.sub(r"^\s*\d+\s*\|", "", raw).strip()
        if line and not line.startswith("```"):
            lines.append(line)
    if len(lines) < 3 or not snippets:
        return False
    code_lines = set()
    for text in snippets.values():
        for line in (text or "").splitlines():
            if line.strip():
                code_lines.add(line.strip())
    hit = sum(1 for line in lines if line in code_lines)
    return hit / len(lines) >= 0.6


def answer_is_thin(question: Dict[str, Any], answer: str, snippets=None) -> bool:
    residual = residual_answer(question, answer)
    compact = re.sub(r"\s+", "", residual)
    if len(compact) < 12:
        return True
    if looks_like_question(residual):
        return True
    if not is_code_question(question):
        # 叙述题：不要求代码动作词，但整段没有任何实质内容仍算空泛
        return not _has_any(residual, NARRATIVE_CUES + BEHAVIOR_CUES + WHERE_CUES + DEPTH_CUES)
    if looks_like_pasted_code(answer, snippets):
        return True
    if question.get("question_kind") == "missing_impl" and not (question.get("code_refs") or []):
        return not (_has_any(residual, WHERE_CUES) or _has_any(residual, DEPTH_CUES))
    return not _has_any(residual, BEHAVIOR_CUES)


CODE_STOP_WORDS = {
    "self", "return", "none", "true", "false", "null", "this", "public", "private", "static",
    "string", "void", "class", "import", "from", "def", "final", "override", "value", "data",
}


def code_detail_hits(question: Dict[str, Any], answer: str, snippets) -> int:
    """回答里提到了几个引用代码中的具体名字或注释里的中文词。返回 -1 表示没有可对照的代码。"""
    refs = question.get("code_refs") or []
    if not snippets or not refs:
        return -1
    parts = []
    for ref in refs:
        lines = (snippets.get(str(ref.get("file") or "")) or "").splitlines()
        start = max(1, int(ref.get("start") or 1))
        end = max(start, int(ref.get("end") or start))
        parts.append("\n".join(lines[start - 1:end]))
    code = "\n".join(parts)
    if not code.strip():
        return -1
    lowered = (answer or "").lower()
    hits = set()
    for name in set(re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", code)):
        low = name.lower()
        if low in CODE_STOP_WORDS:
            continue
        if re.search(r"(?<![a-z0-9_])" + re.escape(low) + r"(?![a-z0-9_])", lowered):
            hits.add(low)
            continue
        pieces = [x.lower() for x in re.split(r"_", name) for x in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", x)]
        if any(len(x) >= 5 and x not in CODE_STOP_WORDS and re.search(r"\b" + re.escape(x) + r"\b", lowered) for x in pieces):
            hits.add(low)
    chinese = set(re.findall(r"[\u4e00-\u9fff]{2,}", code))
    for word in chinese:
        if word in (answer or ""):
            hits.add(word)
    names = {n for n in re.findall(r"[A-Za-z_][A-Za-z0-9_]{3,}", code) if n.lower() not in CODE_STOP_WORDS}
    if len(names) + len(chinese) < 3:
        # 引用片段里几乎没有可对照的名字，不做“泛泛而谈”判断
        return -1
    return len(hits)


def point_supported(question: Dict[str, Any], answer: str, point: str, snippets=None) -> bool:
    if answer_is_thin(question, answer, snippets):
        return False
    if not is_code_question(question):
        return _regular_point_supported(question, answer, point)
    residual = residual_answer(question, answer)
    text = point or ""
    if "哪里" in text or "做在" in text:
        return _has_any(residual, WHERE_CUES)
    if "程度" in text:
        return _has_any(residual, DEPTH_CUES)
    if "失败" in text or "边界" in text:
        return _has_any(residual, FAIL_CUES)
    if "步骤" in text or "行号" in text:
        return _has_any(residual, ["先", "再", "然后", "接着", "步骤", "取出", "组装", "调用", "返回"])
    if "职责" in text or "负责" in text or "做什么" in text:
        return _has_any(residual, BEHAVIOR_CUES)
    return _has_any(residual, BEHAVIOR_CUES + WHERE_CUES + DEPTH_CUES)


# 叙述题得分点里的关键词 → 回答里对应的说法。mock 评分用；真实模式以模型逐条判断为准。
REGULAR_POINT_HINTS = {
    "背景": ("学校", "学院", "大学", "专业", "学生", "年级", "学历", "本科", "硕士"),
    "身份": ("学生", "实习", "求职", "岗位", "应届"),
    "技能": ("熟悉", "掌握", "会", "用过", "Java", "Python", "Spring", "MySQL", "Vue", "Redis", "技术"),
    "项目": ("项目", "系统", "平台", "知识库", "做过", "开发", "搭建"),
    "情境": ("当时", "一次", "团队", "同学", "课程", "实习", "项目", "比赛", "任务"),
    "行动": ("做了", "负责", "推进", "解决", "沟通", "协调", "完成", "实现", "安排", "分工"),
    "结果": ("结果", "最后", "后来", "完成", "上线", "通过", "提升", "解决", "拿到"),
    "反思": ("学到", "改进", "复盘", "下次", "总结", "教训"),
    "负责": ("负责", "做了", "实现", "完成", "模块", "部分", "承担"),
    "步骤": ("先", "再", "然后", "接着", "第一步", "步骤", "流程"),
    "原理": ("原理", "因为", "所以", "机制", "本质", "核心"),
    "概念": ("概念", "定义", "是指", "是一种", "用来", "用于"),
    "场景": ("场景", "适合", "适用", "用于", "用来"),
    "例子": ("例子", "比如", "例如", "举例", "我会"),
    "顺序": ("先", "再", "然后", "接着", "最后", "首先"),
}


def _regular_point_supported(question: Dict[str, Any], answer: str, point: str) -> bool:
    residual = residual_answer(question, answer)
    text = point or ""
    matched_hint = False
    for key, synonyms in REGULAR_POINT_HINTS.items():
        if key in text:
            matched_hint = True
            if _has_any(residual, list(synonyms)):
                return True
    if matched_hint:
        return False
    # 得分点没有命中关键词表时，看得分点里的实词有没有在回答里出现
    words = set(re.findall(r"[A-Za-z]{3,}", text))
    words |= {seg[i:i + 2] for seg in re.findall(r"[\u4e00-\u9fff]+", text) for i in range(len(seg) - 1)}
    words -= {"说明", "讲清", "提到", "给出", "自己", "自身", "岗位", "相关", "内容", "可以", "能够", "表达"}
    return any(w in residual for w in words) if words else True


def enforce_answer_evidence(question: Dict[str, Any], answer: str, raw: Dict[str, Any],
                           snippets=None) -> Dict[str, Any]:
    checked = dict(raw or {})
    covered = [str(item) for item in (checked.get("covered_points") or [])]
    missed = [str(item) for item in (checked.get("missed_points") or [])]
    regular = not is_code_question(question)
    thin = answer_is_thin(question, answer, snippets)
    # 代码题的回答如果一个引用代码里的具体名字都没提到，只能算泛泛而谈，最多保留一个得分点
    generic = (
        not regular
        and question.get("question_kind") != "missing_impl"
        and bool(question.get("code_refs"))
        and not looks_like_pasted_code(answer, snippets)
        and code_detail_hits(question, answer, snippets) == 0
    )
    kept: List[str] = []
    for point in covered:
        if missing_named_detail(point, answer):
            if point not in missed:
                missed.append(point)
            continue
        if generic and kept:
            if point not in missed:
                missed.append(point)
            continue
        if thin:
            if point not in missed:
                missed.append(point)
        elif regular:
            # 叙述题以模型逐条判断为准，程序只拦空泛回答和抄题，不再用代码动作词复核
            kept.append(point)
        elif point_supported(question, answer, point, snippets):
            kept.append(point)
        elif point not in missed:
            missed.append(point)
    # 得分点只要求说出两者适用场景的不同时，回答分别说出两者适合的场景就算覆盖，不要求复述引用代码的配置
    for point in list(missed):
        if scenario_point_covered(point, answer) and point not in kept:
            kept.append(point)
            missed.remove(point)
    checked["covered_points"] = kept
    checked["missed_points"] = missed
    return checked


# 得分点里写明的具体点，回答里要有对应说法才算覆盖
NAMED_DETAILS = {
    "限流": ("限流", "429", "频繁", "rate", "limit"),
    "死信": ("死信", "dead"),
}


def missing_named_detail(point: str, answer: str) -> bool:
    text = (answer or "").lower()
    for name, synonyms in NAMED_DETAILS.items():
        if name in (point or "") and not any(s in text for s in synonyms):
            return True
    return False


def scenario_point_covered(point: str, answer: str) -> bool:
    text = answer or ""
    if "场景" not in (point or "") or "场景" not in text:
        return False
    return _has_any(text, ["适合", "适用于", "用于", "用来"])


def _has_any(text: str, cues: List[str]) -> bool:
    return any(cue in text for cue in cues)
