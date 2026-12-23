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
WHERE_CUES = ["实习", "课程", "项目", "公司", "仓库", "本地", "学校", "没有做过", "没做过", "在"]
DEPTH_CUES = ["实现", "配置", "调用", "负责", "只了解", "跟过", "写过", "调试", "程度", "完成"]
FAIL_CUES = ["失败", "异常", "为空", "超时", "错误", "边界", "中断"]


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


def answer_is_thin(question: Dict[str, Any], answer: str) -> bool:
    residual = residual_answer(question, answer)
    compact = re.sub(r"\s+", "", residual)
    if len(compact) < 12:
        return True
    if question.get("question_kind") == "missing_impl" and not (question.get("code_refs") or []):
        return not (_has_any(residual, WHERE_CUES) or _has_any(residual, DEPTH_CUES))
    return not _has_any(residual, BEHAVIOR_CUES)


def point_supported(question: Dict[str, Any], answer: str, point: str) -> bool:
    if answer_is_thin(question, answer):
        return False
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


def enforce_answer_evidence(question: Dict[str, Any], answer: str, raw: Dict[str, Any]) -> Dict[str, Any]:
    checked = dict(raw or {})
    covered = [str(item) for item in (checked.get("covered_points") or [])]
    missed = [str(item) for item in (checked.get("missed_points") or [])]
    kept: List[str] = []
    for point in covered:
        if point_supported(question, answer, point):
            kept.append(point)
        elif point not in missed:
            missed.append(point)
    checked["covered_points"] = kept
    checked["missed_points"] = missed
    return checked


def _has_any(text: str, cues: List[str]) -> bool:
    return any(cue in text for cue in cues)
