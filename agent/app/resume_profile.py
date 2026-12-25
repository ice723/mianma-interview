"""简历结构化画像、与 JD 的匹配和优化建议。mock 用规则，真实模式走模型后再用规则补全。"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from app.config import settings
from app.gap import split_jd
from app.llm import LlmError, Usage, chat_json
from app.prompts import DATA_RULE, RESUME_SYSTEM, wrap
from app.redact import redact
from app.schema import check_resume_profile
from app.topic_match import KEYWORD_HINTS


SKILL_WORDS = [
    "Java", "Spring Boot", "Spring", "MySQL", "Redis", "Python", "FastAPI", "Vue",
    "JavaScript", "TypeScript", "Docker", "Linux", "Git", "JWT", "SSE", "Kafka",
    "RabbitMQ", "MyBatis", "Maven", "Nginx", "RAG", "LangGraph",
]


def analyze_resume(resume_text: str, jd_text: str = "") -> Dict[str, Any]:
    resume = redact(resume_text or "")
    jd = redact(jd_text or "")
    profile = _profile_rules(resume)
    if not settings.use_mock:
        try:
            parsed = chat_json([
                {"role": "system", "content": RESUME_SYSTEM},
                {"role": "user", "content": DATA_RULE + "\n" + wrap("RESUME", resume[:8000])
                 + ("\n" + wrap("JD", jd[:4000]) if jd else "")},
            ], Usage(), checker=check_resume_profile)
            profile = _merge_profile(profile, parsed)
        except LlmError:
            raise
    match = _match_jd(profile, resume, jd) if jd.strip() else {
        "score": None,
        "matched": [],
        "missing": [],
        "summary": "未提供岗位要求，只给出简历画像。",
    }
    suggestions = _suggestions(profile, match, jd)
    return {
        "profile": profile,
        "match": match,
        "suggestions": suggestions,
        "modelMode": settings.model_mode,
    }


def _profile_rules(resume: str) -> Dict[str, Any]:
    skills = []
    lower = resume.lower()
    for word in SKILL_WORDS:
        if word.lower() in lower and word not in skills:
            skills.append(word)
    for title, keys in KEYWORD_HINTS:
        if any(k.lower() in lower for k in keys) and title not in skills:
            skills.append(title)
    projects = _blocks(resume, ("项目", "系统", "平台", "知识库"))
    experiences = _blocks(resume, ("实习", "工作", "公司", "任职", "经历"))
    education = _blocks(resume, ("大学", "学院", "本科", "硕士", "专业", "学历"))
    if not projects and resume.strip():
        projects = [resume.strip()[:180]]
    summary = resume.strip().splitlines()[0][:80] if resume.strip() else "简历内容较少"
    return {
        "summary": summary,
        "skills": skills[:16],
        "projects": projects[:6],
        "experiences": experiences[:6],
        "education": education[:4],
    }


def _blocks(text: str, keys: tuple) -> List[str]:
    lines = []
    for raw in re.split(r"[\n；;]", text or ""):
        line = raw.strip(" -•\t")
        if len(line) < 4:
            continue
        if any(k.lower() in line.lower() for k in keys):
            lines.append(line[:180])
    uniq = []
    for item in lines:
        if item not in uniq:
            uniq.append(item)
    return uniq


def _merge_profile(base: Dict[str, Any], parsed: Dict[str, Any]) -> Dict[str, Any]:
    merged = dict(base)
    for key in ("summary",):
        value = str(parsed.get(key) or "").strip()
        if value:
            merged[key] = value[:200]
    for key in ("skills", "projects", "experiences", "education"):
        items = parsed.get(key)
        if isinstance(items, list) and items:
            cleaned = [str(x).strip()[:180] for x in items if str(x).strip()]
            if cleaned:
                merged[key] = cleaned[:12]
    return merged


def _match_jd(profile: Dict[str, Any], resume: str, jd: str) -> Dict[str, Any]:
    requirements = split_jd(jd)
    matched = []
    missing = []
    blob = resume + " " + " ".join(profile.get("skills") or [])
    for req in requirements:
        text = req.get("text") or ""
        hit = any(s.lower() in blob.lower() for s in (profile.get("skills") or []) if s.lower() in text.lower())
        if not hit:
            hit = any(tok.lower() in resume.lower() for tok in re.findall(r"[A-Za-z]{3,}|[\u4e00-\u9fff]{2,}", text)[:6])
        row = {"requirement": text, "hit": bool(hit)}
        if hit:
            matched.append(row)
        else:
            missing.append(row)
    total = max(1, len(requirements))
    score = round(10.0 * len(matched) / total, 1)
    summary = f"岗位要求 {len(requirements)} 条，简历能对上 {len(matched)} 条。"
    return {"score": score, "matched": matched, "missing": missing, "summary": summary, "requirements": requirements}


def _suggestions(profile: Dict[str, Any], match: Dict[str, Any], jd: str) -> List[str]:
    tips = []
    if not profile.get("skills"):
        tips.append("简历里还看不出明确技能栈，建议单独列出语言、框架和中间件。")
    if not profile.get("projects"):
        tips.append("缺少项目描述。建议写清项目目标、你负责的模块和结果。")
    if not profile.get("experiences"):
        tips.append("经历部分偏少。实习或课程项目也可以按时间写职责和产出。")
    for item in match.get("missing") or []:
        tips.append("岗位要求「" + str(item.get("requirement")) + "」在简历里不够明显，建议补上对应经历或说明目前掌握程度。")
        if len(tips) >= 6:
            break
    if jd and not match.get("missing"):
        tips.append("简历和当前 JD 的关键词基本对得上，面试时准备把项目细节讲具体。")
    if not tips:
        tips.append("可以把每段项目写成：背景、你做了什么、用了什么技术、结果如何。")
    return tips[:8]
