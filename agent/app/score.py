"""等级和总分由代码按规则计算。模型少给字段时，不能悄悄当成 0 分。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple


REQUIRED_FIELDS = ("covered_points", "missed_points", "incorrect_claims")

TOTAL_RULE = (
    "总分是各轮得分的加权平均：普通题权重 1，追问权重 0.5。"
    "某一轮无法评分时，该轮不计入；如果没有任何可计分的轮次，总分显示为无法评分。"
)


class IncompleteEvaluation(ValueError):
    pass


def require_fields(payload: Dict[str, Any]) -> None:
    missing = [name for name in REQUIRED_FIELDS if name not in payload or payload.get(name) is None]
    if missing:
        raise IncompleteEvaluation("评分结果缺少字段：" + "、".join(missing))
    if not isinstance(payload.get("covered_points"), list) or not isinstance(payload.get("missed_points"), list):
        raise IncompleteEvaluation("covered_points / missed_points 必须是列表")
    if not isinstance(payload.get("incorrect_claims"), list):
        raise IncompleteEvaluation("incorrect_claims 必须是列表")


def score_answer(rubric: Dict[str, Any], evaluation: Dict[str, Any],
                 unknown_identifiers: List[str]) -> Dict[str, Any]:
    """
    规则（方便面试时讲）：
    - 必须提到的点，每点 2 分，按覆盖比例给分，满分 8
    - 加分点最多 2 分
    - 每条与代码矛盾的说法扣 2 分
    - 每个查不到的标识符扣 1 分
    - 最终夹在 0 到 10
    """
    require_fields(evaluation)
    must = list(rubric.get("must_points") or [])
    good = list(rubric.get("good_points") or [])
    covered = [str(x) for x in evaluation.get("covered_points") or []]
    missed = [str(x) for x in evaluation.get("missed_points") or []]
    claims = evaluation.get("incorrect_claims") or []

    must_hit = sum(1 for point in must if _hit(point, covered))
    good_hit = sum(1 for point in good if _hit(point, covered))
    must_score = 0.0 if not must else 8.0 * must_hit / len(must)
    good_score = 0.0 if not good else 2.0 * good_hit / len(good)
    penalty = 2.0 * len(claims) + 1.0 * len(unknown_identifiers)
    raw = must_score + good_score - penalty
    score = max(0.0, min(10.0, round(raw, 1)))
    fabricated = [name for name in unknown_identifiers if looks_like_project_class(name)]
    capped = False
    if fabricated and score >= WEAK_CEILING:
        # 回答里出现索引和源码里都查不到的类名，说明可能在编造项目代码，最高只能是“薄弱”
        score = WEAK_CEILING - 0.1
        capped = True
    result = {
        "status": "SCORED",
        "score": score,
        "grade": grade_of(score),
        "must_hit": must_hit,
        "must_total": len(must),
        "covered_points": covered,
        "missed_points": missed if missed else [p for p in must if not _hit(p, covered)],
        "incorrect_claims": claims,
        "unknown_identifiers": unknown_identifiers,
    }
    if capped:
        result["fabricated_identifiers"] = fabricated
        result["cap_reason"] = "回答提到了仓库里查不到的类名：" + "、".join(fabricated[:5]) + "，最高只能评为薄弱"
    return result


def incomplete_result(reason: str) -> Dict[str, Any]:
    return {
        "status": "INCOMPLETE",
        "score": None,
        "grade": "无法评分",
        "reason": reason,
        "covered_points": [],
        "missed_points": [],
        "incorrect_claims": [],
        "unknown_identifiers": [],
    }


WEAK_CEILING = 6.0


def looks_like_project_class(name: str) -> bool:
    """驼峰式、首字母大写、长度至少 6 的名字，像是项目里的类名。全大写的缩写不算。"""
    import re
    if len(name) < 6 or not name[0].isupper() or name.isupper():
        return False
    return bool(re.search(r"[a-z]", name)) and bool(re.search(r"[A-Z].*[A-Z]", name))


def grade_of(score: float) -> str:
    if score >= 8:
        return "掌握"
    if score >= 6:
        return "基本掌握"
    if score >= 4:
        return "薄弱"
    return "未掌握"


def session_total(question_scores: List[Tuple[float, bool]]) -> Optional[float]:
    """question_scores: (score, is_followup)。追问按 0.5 权重。缺分的题不参加平均。"""
    weighted = 0.0
    weight = 0.0
    for score, is_followup in question_scores:
        w = 0.5 if is_followup else 1.0
        weighted += score * w
        weight += w
    if weight == 0:
        return None
    return round(weighted / weight, 1)


def _hit(point: str, covered: List[str]) -> bool:
    needle = point.strip()
    for item in covered:
        if needle == item.strip() or needle in item or item in needle:
            return True
    return False
