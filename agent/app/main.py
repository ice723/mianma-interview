"""Agent HTTP 入口。只接受带内部令牌的 Java 调用。"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from app.config import settings
from app.gap import analyze_gaps, split_jd
from app.interview_logic import evaluate_answer
from app.resume_profile import analyze_resume
from app.graph import build_graph
from app.index_build import build_index
from app.java_api import set_trace_id
from app.llm import LlmError
from app.repo_fetch import RepoRejected, download_repo, extract_uploaded_zip
from app.runtime import resume_interview, snapshot, start_interview
from app.secret_guard import check_internal_token
from app.zipsafe import ZipRejected

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)

app = FastAPI(title="面码 Agent 服务")


def _check(token: str | None) -> None:
    if token != settings.internal_token:
        raise HTTPException(status_code=403, detail="内部令牌无效")


@app.on_event("startup")
def on_startup() -> None:
    Path(settings.data_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.repo_store).mkdir(parents=True, exist_ok=True)
    check_internal_token(settings.host, settings.internal_token)
    build_graph()
    logger.info("Agent 启动，模型模式=%s", settings.model_mode)


@app.get("/health")
def health() -> Dict[str, Any]:
    return {"status": "UP", "modelMode": settings.model_mode}


class ParseRequest(BaseModel):
    repoId: int
    repoUrl: str | None = None
    zipPath: str | None = None


@app.post("/internal/repos/parse")
def parse_repo(payload: ParseRequest, x_internal_token: str | None = Header(default=None),
               x_trace_id: str | None = Header(default=None)) -> Dict[str, Any]:
    _check(x_internal_token)
    set_trace_id(x_trace_id or "")
    dest = Path(settings.repo_store) / str(payload.repoId)
    dest.mkdir(parents=True, exist_ok=True)
    try:
        commit = ""
        branch = ""
        source = "zip"
        if payload.repoUrl:
            meta = download_repo(payload.repoUrl, dest)
            root = Path(meta["root"])
            commit = meta["commit_sha"]
            branch = meta["branch"]
            source = meta["platform"]
        elif payload.zipPath:
            zip_path = Path(payload.zipPath)
            if not zip_path.exists():
                raise HTTPException(status_code=400, detail="找不到上传的 zip")
            root = extract_uploaded_zip(zip_path, dest)
        else:
            raise HTTPException(status_code=400, detail="需要仓库地址或 zip 路径")
        index = build_index(root)
        return {
            "ok": True,
            "commitSha": commit,
            "branch": branch,
            "source": source,
            "root": str(root),
            "fileCount": len(index["files"]),
            "files": index["files"],
            "symbols": index["symbols"],
            "parseErrors": index.get("parse_errors") or [],
            "modelMode": settings.model_mode,
        }
    except (RepoRejected, ZipRejected) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class AnalyzeRequest(BaseModel):
    jdText: str
    resumeText: str
    files: list = []
    symbols: list = []
    repoRoot: str | None = None


@app.post("/internal/analyze")
def analyze(payload: AnalyzeRequest, x_internal_token: str | None = Header(default=None),
            x_trace_id: str | None = Header(default=None)) -> Dict[str, Any]:
    _check(x_internal_token)
    set_trace_id(x_trace_id or "")
    try:
        requirements = split_jd(payload.jdText)
        if payload.repoRoot:
            index = build_index(Path(payload.repoRoot))
            gaps = analyze_gaps(requirements, payload.resumeText, index["files"], index["symbols"], index["snippets"],
                                     index.get("aux_texts"))
        else:
            gaps = _resume_only_gaps(requirements, payload.resumeText)
    except LlmError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    profile = analyze_resume(payload.resumeText, payload.jdText)
    return {
        "requirements": requirements,
        "gaps": gaps,
        "resumeProfile": profile,
        "modelMode": settings.model_mode,
    }


class ResumeAnalyzeRequest(BaseModel):
    resumeText: str
    jdText: str | None = None


@app.post("/internal/resumes/analyze")
def resume_analyze(payload: ResumeAnalyzeRequest, x_internal_token: str | None = Header(default=None),
                   x_trace_id: str | None = Header(default=None)) -> Dict[str, Any]:
    _check(x_internal_token)
    set_trace_id(x_trace_id or "")
    try:
        return analyze_resume(payload.resumeText, payload.jdText or "")
    except LlmError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


class WeakPracticeRequest(BaseModel):
    pointText: str
    topic: str | None = None
    answerText: str
    jdText: str | None = None
    resumeText: str | None = None


@app.post("/internal/weak-points/practice")
def weak_practice(payload: WeakPracticeRequest, x_internal_token: str | None = Header(default=None),
                  x_trace_id: str | None = Header(default=None)) -> Dict[str, Any]:
    _check(x_internal_token)
    set_trace_id(x_trace_id or "")
    question = {
        "question": "请说明：" + (payload.pointText or ""),
        "must_points": [payload.pointText],
        "good_points": ["能结合岗位或项目举例"],
        "code_refs": [],
        "question_kind": "regular",
        "code_check": False,
    }
    try:
        evaluation = evaluate_answer(question, payload.answerText or "", [], {}, code_check=False)
    except LlmError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    mastered = evaluation.get("status") == "SCORED" and float(evaluation.get("score") or 0) >= 6
    evaluation["mastered"] = mastered
    evaluation["modelMode"] = settings.model_mode
    evaluation["reference_answer"] = "围绕「" + (payload.pointText or "") + "」讲清概念、做法和项目里的用法。"
    return evaluation


def _resume_only_gaps(requirements: list, resume_text: str) -> list:
    resume = (resume_text or "").lower()
    gaps = []
    for req in requirements:
        text = str(req.get("text") or "")
        hit = any(tok.lower() in resume for tok in text.replace("，", " ").split() if len(tok) >= 2)
        if not hit:
            hit = text[:4] in (resume_text or "")
        gaps.append({
            "requirement": text,
            "resume_evidence": "简历中有相关表述" if hit else "",
            "code_evidence": [],
            "compare_evidence": [],
            "status": "COVERED" if hit else "MISSING",
            "note": "未关联仓库，只对照了岗位要求和简历。",
        })
    return gaps


@app.post("/internal/interviews/start")
def start(payload: Dict[str, Any], x_internal_token: str | None = Header(default=None),
          x_trace_id: str | None = Header(default=None)) -> Dict[str, Any]:
    _check(x_internal_token)
    set_trace_id(x_trace_id or "")
    if not payload.get("threadId") or not payload.get("sessionId"):
        raise HTTPException(status_code=400, detail="缺少 threadId / sessionId")
    if payload.get("useRepo") and not payload.get("repoRoot"):
        raise HTTPException(status_code=400, detail="本场选择了关联仓库，但仓库还没解析完成")
    start_interview(payload)
    return {"accepted": True, "threadId": payload["threadId"], "modelMode": settings.model_mode}


@app.post("/internal/interviews/{thread_id}/resume")
def resume(thread_id: str, payload: Dict[str, Any], x_internal_token: str | None = Header(default=None),
           x_trace_id: str | None = Header(default=None)) -> Dict[str, Any]:
    _check(x_internal_token)
    set_trace_id(x_trace_id or "")
    resume_interview(thread_id, payload)
    return {"accepted": True, "threadId": thread_id}


@app.get("/internal/interviews/{thread_id}")
def get_interview(thread_id: str, x_internal_token: str | None = Header(default=None)) -> Dict[str, Any]:
    _check(x_internal_token)
    return snapshot(thread_id)
