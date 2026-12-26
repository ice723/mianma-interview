package com.mianma.interview.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mianma.common.security.LoginUser;
import com.mianma.interview.client.AgentClient;
import com.mianma.interview.entity.*;
import com.mianma.interview.mapper.*;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.LocalDateTime;
import java.util.*;

@Service
public class InterviewService {
    private final InterviewSessionMapper sessionMapper;
    private final InterviewQuestionMapper questionMapper;
    private final InterviewTurnMapper turnMapper;
    private final AnswerEvaluationMapper evaluationMapper;
    private final WeakPointMapper weakPointMapper;
    private final WeakPracticeMapper practiceMapper;
    private final GapItemMapper gapMapper;
    private final RepoSourceMapper repoMapper;
    private final ResumeMapper resumeMapper;
    private final JobTargetMapper targetMapper;
    private final RunTraceMapper traceMapper;
    private final AccessService accessService;
    private final AgentClient agentClient;
    private final ObjectMapper objectMapper = new ObjectMapper();

    public InterviewService(InterviewSessionMapper sessionMapper, InterviewQuestionMapper questionMapper,
                            InterviewTurnMapper turnMapper, AnswerEvaluationMapper evaluationMapper,
                            WeakPointMapper weakPointMapper, WeakPracticeMapper practiceMapper,
                            GapItemMapper gapMapper, RepoSourceMapper repoMapper,
                            ResumeMapper resumeMapper, JobTargetMapper targetMapper, RunTraceMapper traceMapper,
                            AccessService accessService, AgentClient agentClient) {
        this.sessionMapper = sessionMapper;
        this.questionMapper = questionMapper;
        this.turnMapper = turnMapper;
        this.evaluationMapper = evaluationMapper;
        this.weakPointMapper = weakPointMapper;
        this.practiceMapper = practiceMapper;
        this.gapMapper = gapMapper;
        this.repoMapper = repoMapper;
        this.resumeMapper = resumeMapper;
        this.targetMapper = targetMapper;
        this.traceMapper = traceMapper;
        this.accessService = accessService;
        this.agentClient = agentClient;
    }

    public InterviewSession start(LoginUser user, Long targetId) {
        return start(user, targetId, Map.of());
    }

    public InterviewSession start(LoginUser user, Long targetId, Map<String, Object> settings) {
        JobTarget target = accessService.requireTarget(user.getId(), targetId);
        if (!"READY".equals(target.getStatus())) {
            throw new IllegalArgumentException("对照还没完成，请稍后再开始面试");
        }
        RepoSource repo = repoMapper.selectOne(new LambdaQueryWrapper<RepoSource>().eq(RepoSource::getJobTargetId, targetId));
        Resume resume = resumeMapper.selectOne(new LambdaQueryWrapper<Resume>().eq(Resume::getJobTargetId, targetId));
        if (resume == null) {
            throw new IllegalArgumentException("还没有可用简历，请先完善目标岗位");
        }
        boolean wantRepo = truthy(settings.get("useRepo"));
        if (wantRepo && (repo == null || repo.getLocalRoot() == null || repo.getLocalRoot().isBlank())) {
            throw new IllegalArgumentException("本场选择了关联仓库，但仓库还没解析完成");
        }
        String interviewType = textOr(settings.get("interviewType"), "COMPREHENSIVE");
        String difficulty = textOr(settings.get("difficulty"), "INTERN");
        int maxTurns = intOr(settings.get("maxTurns"), 8);
        int maxTopics = intOr(settings.get("maxTopics"), Math.max(3, Math.min(maxTurns, 8)));
        InterviewSession session = new InterviewSession();
        session.setUserId(user.getId());
        session.setJobTargetId(targetId);
        session.setRepoId(repo == null ? null : repo.getId());
        session.setThreadId("iv-" + UUID.randomUUID().toString().replace("-", ""));
        session.setStatus("STARTING");
        session.setCurrentTurn(0);
        session.setModelMode(target.getModelMode() == null ? "mock" : target.getModelMode());
        session.setInterviewType(interviewType);
        session.setDifficulty(difficulty);
        session.setMaxTurns(maxTurns);
        session.setUseRepo(wantRepo ? 1 : 0);
        try {
            session.setSettingsJson(objectMapper.writeValueAsString(settings == null ? Map.of() : settings));
        } catch (Exception ex) {
            session.setSettingsJson("{}");
        }
        session.setCreatedAt(LocalDateTime.now());
        session.setUpdatedAt(LocalDateTime.now());
        sessionMapper.insert(session);

        List<GapItem> gaps = gapMapper.selectList(new LambdaQueryWrapper<GapItem>().eq(GapItem::getJobTargetId, targetId));
        List<WeakPoint> weaks;
        if (repo != null) {
            weaks = weakPointMapper.selectList(new LambdaQueryWrapper<WeakPoint>()
                    .eq(WeakPoint::getUserId, user.getId())
                    .in(WeakPoint::getRepoId, sameRepoIds(user.getId(), repo))
                    .eq(WeakPoint::getStatus, "待复习")
                    .orderByDesc(WeakPoint::getLastSeenAt));
        } else {
            weaks = weakPointMapper.selectList(new LambdaQueryWrapper<WeakPoint>()
                    .eq(WeakPoint::getUserId, user.getId())
                    .eq(WeakPoint::getJobTargetId, targetId)
                    .eq(WeakPoint::getStatus, "待复习")
                    .orderByDesc(WeakPoint::getLastSeenAt));
        }
        weaks = dedupeWeakPoints(weaks);
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("threadId", session.getThreadId());
        payload.put("sessionId", session.getId());
        payload.put("repoRoot", wantRepo && repo != null ? repo.getLocalRoot() : "");
        payload.put("jdText", target.getJdText());
        payload.put("resumeText", resume.getContentText());
        payload.put("gaps", gaps.stream().map(this::gapMap).toList());
        payload.put("weakPoints", weaks.stream().map(this::weakMap).toList());
        payload.put("interviewType", interviewType);
        payload.put("difficulty", difficulty);
        payload.put("maxTurns", maxTurns);
        payload.put("maxTopics", maxTopics);
        payload.put("useRepo", wantRepo);
        try {
            agentClient.startInterview(payload);
        } catch (RuntimeException ex) {
            // Python 没接住开始请求时，不能让场次一直停在“正在开始”
            session.setStatus("FAILED");
            session.setErrorMessage("智能体服务没有接受开始面试的请求，请稍后重新开始一场面试");
            session.setUpdatedAt(LocalDateTime.now());
            sessionMapper.updateById(session);
            throw ex;
        }
        return session;
    }

    /**
     * Python 在后台出题或评分时失败（例如真实模型调用失败），只会把自己的状态记成 FAILED。
     * 页面查询时顺带核对一次，把仍停在开始或评分中的场次标成失败并写明原因。
     */
    private void syncAgentFailure(InterviewSession session) {
        String status = session.getStatus();
        if (!"STARTING".equals(status) && !"SCORING".equals(status)) {
            return;
        }
        Map<String, Object> snap;
        try {
            snap = agentClient.getInterview(session.getThreadId());
        } catch (RuntimeException ex) {
            return;
        }
        Object metaObj = snap == null ? null : snap.get("meta");
        if (!(metaObj instanceof Map<?, ?> meta) || !"FAILED".equals(String.valueOf(meta.get("status")))) {
            return;
        }
        session.setStatus("FAILED");
        session.setErrorMessage(failureMessage(snap.get("failure")));
        session.setUpdatedAt(LocalDateTime.now());
        sessionMapper.updateById(session);
    }

    /**
     * 按智能体服务给出的失败原因，返回固定的中文提示。只认原因分类，不转述任何原始错误文字，
     * 避免把 Key、上游返回内容或堆栈显示到页面。
     */
    public static String failureMessage(Object failure) {
        String kind = "";
        if (failure instanceof Map<?, ?> map && map.get("kind") != null) {
            kind = String.valueOf(map.get("kind"));
        }
        return switch (kind) {
            case "BALANCE" -> "大模型账户余额不足，本场面试已停止。充值后可以重新开始一场面试。";
            case "AUTH" -> "大模型 API Key 无效或没有权限，本场面试已停止。请检查服务端的模型配置后重新开始。";
            case "TIMEOUT" -> "调用大模型超时，本场面试已停止。请稍后重新开始一场面试。";
            case "RATE_LIMIT" -> "大模型服务限流（请求过于频繁），本场面试已停止。请稍后重新开始一场面试。";
            case "BAD_OUTPUT" -> "大模型多次返回的内容不合格（格式不对、内容为空或被截断），本场面试已停止。请重新开始一场面试。";
            case "UNAVAILABLE" -> "大模型服务暂时不可用或连接失败，本场面试已停止。请稍后重新开始一场面试。";
            default -> "面试过程中出现错误，本场面试已停止。请稍后重新开始一场面试。";
        };
    }

    public Map<String, Object> view(Long userId, Long sessionId) {
        InterviewSession session = accessService.requireSession(userId, sessionId);
        syncAgentFailure(session);
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("session", session);
        InterviewQuestion question = null;
        if (session.getCurrentTurn() != null && session.getCurrentTurn() > 0) {
            question = questionMapper.selectOne(new LambdaQueryWrapper<InterviewQuestion>()
                    .eq(InterviewQuestion::getSessionId, sessionId)
                    .eq(InterviewQuestion::getTurnNo, session.getCurrentTurn()));
        }
        map.put("question", publicQuestion(question, "FINISHED".equals(session.getStatus())));
        List<InterviewTurn> turns = turnMapper.selectList(new LambdaQueryWrapper<InterviewTurn>()
                .eq(InterviewTurn::getSessionId, sessionId)
                .orderByAsc(InterviewTurn::getTurnNo));
        map.put("turns", turns);
        if ("FAILED".equals(session.getStatus())) {
            // 面试中断后，把已经回答过的题目和回答一起给页面，用户能看到已答内容
            map.put("answered", answeredTurns(sessionId, turns));
        }
        if ("FINISHED".equals(session.getStatus())) {
            map.put("report", readJson(session.getReportJson()));
            map.put("questions", questionMapper.selectList(new LambdaQueryWrapper<InterviewQuestion>()
                    .eq(InterviewQuestion::getSessionId, sessionId)
                    .orderByAsc(InterviewQuestion::getTurnNo)));
            map.put("evaluations", evaluationsOf(sessionId));
            map.put("historyCompare", historyCompare(userId, session));
        }
        map.put("replay", replayOf(sessionId));
        return map;
    }

    @Transactional
    public Map<String, Object> submit(LoginUser user, Long sessionId, Integer turnNo, String answerText) {
        return submit(user, sessionId, turnNo, answerText, "");
    }

    @Transactional
    public Map<String, Object> submit(LoginUser user, Long sessionId, Integer turnNo, String answerText, String action) {
        InterviewSession session = accessService.requireSession(user.getId(), sessionId);
        String act = action == null ? "" : action.trim();
        if (!"skip".equals(act) && !"finish".equals(act) && (answerText == null || answerText.isBlank())) {
            throw new IllegalArgumentException("回答不能为空");
        }
        if ("skip".equals(act) && (answerText == null || answerText.isBlank())) {
            answerText = "（跳过本题）";
        }
        if ("finish".equals(act) && (answerText == null || answerText.isBlank())) {
            answerText = "（提前结束）";
        }
        InterviewTurn existed = turnMapper.selectOne(new LambdaQueryWrapper<InterviewTurn>()
                .eq(InterviewTurn::getSessionId, sessionId)
                .eq(InterviewTurn::getTurnNo, turnNo));
        TurnGuard.Result result = TurnGuard.check(session.getCurrentTurn(), turnNo, existed != null);
        if (result == TurnGuard.Result.OUT_OF_ORDER) {
            throw new IllegalArgumentException("轮次不匹配，请按当前题目作答");
        }
        if (result == TurnGuard.Result.DUPLICATE) {
            Map<String, Object> dup = new LinkedHashMap<>();
            dup.put("duplicate", true);
            dup.put("turnNo", turnNo);
            return dup;
        }
        if (!"WAITING_ANSWER".equals(session.getStatus())) {
            throw new IllegalArgumentException("当前不在等待回答");
        }
        InterviewQuestion question = questionMapper.selectOne(new LambdaQueryWrapper<InterviewQuestion>()
                .eq(InterviewQuestion::getSessionId, sessionId)
                .eq(InterviewQuestion::getTurnNo, turnNo));
        InterviewTurn turn = new InterviewTurn();
        turn.setSessionId(sessionId);
        turn.setQuestionId(question == null ? null : question.getId());
        turn.setTurnNo(turnNo);
        turn.setAnswerText(answerText);
        turn.setSubmittedAt(LocalDateTime.now());
        try {
            turnMapper.insert(turn);
        } catch (DuplicateKeyException ex) {
            Map<String, Object> dup = new LinkedHashMap<>();
            dup.put("duplicate", true);
            dup.put("turnNo", turnNo);
            return dup;
        }
        session.setStatus("SCORING");
        sessionMapper.updateById(session);
        Map<String, Object> resume = new LinkedHashMap<>();
        resume.put("turnNo", turnNo);
        resume.put("answerText", answerText);
        if (!act.isBlank()) {
            resume.put("action", act);
        }
        agentClient.resume(session.getThreadId(), resume);
        Map<String, Object> ok = new LinkedHashMap<>();
        ok.put("duplicate", false);
        ok.put("turnNo", turnNo);
        return ok;
    }

    @Transactional
    public void onWaiting(Long sessionId, Map<String, Object> payload) {
        InterviewSession session = sessionMapper.selectById(sessionId);
        if (session == null) {
            throw new IllegalArgumentException("面试场次不存在");
        }
        @SuppressWarnings("unchecked")
        Map<String, Object> question = (Map<String, Object>) payload.get("question");
        @SuppressWarnings("unchecked")
        Map<String, Object> rubric = (Map<String, Object>) payload.getOrDefault("rubric", Map.of());
        int turnNo = Integer.parseInt(String.valueOf(payload.get("turnNo")));
        // 回答提交后状态是 SCORING。恢复执行时 wait_answer 会从头重跑，再次通知“第 N 轮等待回答”，
        // 这一轮的回答已经保存，不能把场次改回等待回答，否则之后评分或出题失败时页面看不出失败。
        if ("SCORING".equals(session.getStatus()) && session.getCurrentTurn() != null
                && turnNo == session.getCurrentTurn()) {
            return;
        }
        InterviewQuestion existed = questionMapper.selectOne(new LambdaQueryWrapper<InterviewQuestion>()
                .eq(InterviewQuestion::getSessionId, sessionId)
                .eq(InterviewQuestion::getTurnNo, turnNo));
        // interrupt 恢复时节点会重跑，同一轮题目只写一次
        if (existed == null) {
            InterviewQuestion row = new InterviewQuestion();
            row.setSessionId(sessionId);
            row.setTurnNo(turnNo);
            row.setQuestionText(String.valueOf(question.get("questionText")));
            row.setTopic(String.valueOf(question.getOrDefault("topic", "")));
            row.setIsFollowup(Boolean.TRUE.equals(question.get("isFollowup")) ? 1 : 0);
            row.setQuestionKind(question.get("questionKind") == null ? "" : String.valueOf(question.get("questionKind")));
            row.setStage(question.get("stage") == null ? "" : String.valueOf(question.get("stage")));
            try {
                row.setCodeRefs(objectMapper.writeValueAsString(question.get("codeRefs")));
                row.setRubricJson(objectMapper.writeValueAsString(rubric));
            } catch (Exception ex) {
                throw new IllegalStateException("保存题目失败");
            }
            row.setSnippet(question.get("snippet") == null ? "" : String.valueOf(question.get("snippet")));
            questionMapper.insert(row);
        }
        session.setCurrentTurn(turnNo);
        session.setStatus("WAITING_ANSWER");
        session.setModelMode(String.valueOf(payload.getOrDefault("modelMode", session.getModelMode())));
        session.setUpdatedAt(LocalDateTime.now());
        sessionMapper.updateById(session);
    }

    @Transactional
    @SuppressWarnings("unchecked")
    public void onComplete(Long sessionId, Map<String, Object> payload) {
        InterviewSession session = sessionMapper.selectById(sessionId);
        if (session == null) {
            throw new IllegalArgumentException("面试场次不存在");
        }
        Map<String, Object> report = (Map<String, Object>) payload.get("report");
        try {
            session.setReportJson(objectMapper.writeValueAsString(report));
        } catch (Exception ex) {
            throw new IllegalStateException("保存报告失败");
        }
        Object total = report.get("totalScore");
        if (total != null && !"null".equals(String.valueOf(total))) {
            session.setTotalScore(new BigDecimal(String.valueOf(total)));
        } else {
            session.setTotalScore(null);
        }
        session.setGrade(String.valueOf(report.getOrDefault("grade", "无法评分")));
        session.setStatus("FINISHED");
        session.setModelMode(String.valueOf(payload.getOrDefault("modelMode", session.getModelMode())));
        session.setUpdatedAt(LocalDateTime.now());
        sessionMapper.updateById(session);
        persistEvaluations(session, report);
        persistWeakPoints(session, report);
    }

    public void onTrace(Map<String, Object> body) {
        String runId = String.valueOf(body.get("runId"));
        Long count = traceMapper.selectCount(new LambdaQueryWrapper<RunTrace>().eq(RunTrace::getRunId, runId));
        RunTrace trace = new RunTrace();
        trace.setRunId(runId);
        Object sid = body.get("sessionId");
        trace.setSessionId(sid == null ? null : Long.valueOf(String.valueOf(sid)));
        trace.setSeq(count.intValue() + 1);
        trace.setNodeName(String.valueOf(body.getOrDefault("nodeName", "")));
        trace.setTitle(String.valueOf(body.getOrDefault("title", "")));
        try {
            trace.setDetailJson(objectMapper.writeValueAsString(body.get("detail")));
        } catch (Exception ex) {
            trace.setDetailJson("{}");
        }
        trace.setCreatedAt(LocalDateTime.now());
        traceMapper.insert(trace);
    }

    public List<RunTrace> traces(Long userId, Long sessionId) {
        InterviewSession session = accessService.requireSession(userId, sessionId);
        return traceMapper.selectList(new LambdaQueryWrapper<RunTrace>()
                .eq(RunTrace::getRunId, session.getThreadId())
                .orderByAsc(RunTrace::getSeq));
    }

    public List<WeakPoint> weakPoints(Long userId) {
        List<WeakPoint> rows = weakPointMapper.selectList(new LambdaQueryWrapper<WeakPoint>()
                .eq(WeakPoint::getUserId, userId)
                .orderByDesc(WeakPoint::getLastSeenAt));
        return dedupeWeakPoints(rows);
    }

    /** 当前用户上传过的、内容指纹相同的仓库 id（包括自己）。 */
    List<Long> sameRepoIds(Long userId, RepoSource repo) {
        List<Long> ids = new ArrayList<>();
        ids.add(repo.getId());
        String fingerprint = RepoFingerprint.of(repo.getLocalRoot());
        if (fingerprint.isEmpty()) {
            return ids;
        }
        List<RepoSource> repos = repoMapper.selectList(new LambdaQueryWrapper<RepoSource>().eq(RepoSource::getUserId, userId));
        for (RepoSource other : repos) {
            if (!other.getId().equals(repo.getId()) && fingerprint.equals(RepoFingerprint.of(other.getLocalRoot()))) {
                ids.add(other.getId());
            }
        }
        return ids;
    }

    /**
     * 同一个仓库（按内容指纹）下，主题和得分点文字相同的薄弱点只保留一条。
     * 合并后的漏掉次数相加；只要有一条还是“待复习”，合并结果就是“待复习”。
     */
    List<WeakPoint> dedupeWeakPoints(List<WeakPoint> rows) {
        Map<Long, String> fingerprints = new HashMap<>();
        Map<String, WeakPoint> merged = new LinkedHashMap<>();
        for (WeakPoint row : rows) {
            String fp = fingerprints.computeIfAbsent(row.getRepoId(), id -> {
                RepoSource repo = repoMapper.selectById(id);
                String value = repo == null ? "" : RepoFingerprint.of(repo.getLocalRoot());
                return value.isEmpty() ? "repo:" + id : value;
            });
            String key = fp + "\u0000" + String.valueOf(row.getTopic()) + "\u0000" + row.getPointText();
            WeakPoint kept = merged.get(key);
            if (kept == null) {
                merged.put(key, row);
                continue;
            }
            kept.setMissCount((kept.getMissCount() == null ? 0 : kept.getMissCount())
                    + (row.getMissCount() == null ? 0 : row.getMissCount()));
            if ("待复习".equals(row.getStatus())) {
                kept.setStatus("待复习");
            }
        }
        return new ArrayList<>(merged.values());
    }

    public List<Map<String, Object>> sessions(Long userId, Long targetId) {
        accessService.requireTarget(userId, targetId);
        List<InterviewSession> rows = sessionMapper.selectList(new LambdaQueryWrapper<InterviewSession>()
                .eq(InterviewSession::getUserId, userId)
                .eq(InterviewSession::getJobTargetId, targetId)
                .orderByAsc(InterviewSession::getId));
        List<Map<String, Object>> list = new ArrayList<>();
        int seq = 1;
        for (InterviewSession row : rows) {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("id", row.getId());
            item.put("seq", seq++);
            item.put("status", row.getStatus());
            item.put("grade", row.getGrade());
            item.put("totalScore", row.getTotalScore());
            item.put("modelMode", row.getModelMode());
            item.put("currentTurn", row.getCurrentTurn());
            list.add(item);
        }
        Collections.reverse(list);
        return list;
    }

    @SuppressWarnings("unchecked")
    private void persistEvaluations(InterviewSession session, Map<String, Object> report) {
        List<Map<String, Object>> evaluations = (List<Map<String, Object>>) report.getOrDefault("evaluations", List.of());
        for (Map<String, Object> item : evaluations) {
            int turnNo = Integer.parseInt(String.valueOf(item.get("turn_no")));
            InterviewTurn turn = turnMapper.selectOne(new LambdaQueryWrapper<InterviewTurn>()
                    .eq(InterviewTurn::getSessionId, session.getId())
                    .eq(InterviewTurn::getTurnNo, turnNo));
            if (turn == null) {
                continue;
            }
            AnswerEvaluation existed = evaluationMapper.selectOne(new LambdaQueryWrapper<AnswerEvaluation>()
                    .eq(AnswerEvaluation::getTurnId, turn.getId()));
            if (existed != null) {
                continue;
            }
            AnswerEvaluation row = new AnswerEvaluation();
            row.setTurnId(turn.getId());
            row.setStatus(String.valueOf(item.getOrDefault("status", "INCOMPLETE")));
            Object score = item.get("score");
            row.setScore(score == null || "null".equals(String.valueOf(score)) ? null : new BigDecimal(String.valueOf(score)));
            row.setGrade(item.get("grade") == null ? null : String.valueOf(item.get("grade")));
            try {
                row.setCoveredPoints(objectMapper.writeValueAsString(item.get("covered_points")));
                row.setMissedPoints(objectMapper.writeValueAsString(item.get("missed_points")));
                row.setIncorrectClaims(objectMapper.writeValueAsString(item.get("incorrect_claims")));
                row.setUnknownIdentifiers(objectMapper.writeValueAsString(item.get("unknown_identifiers")));
            } catch (Exception ignored) {
            }
            row.setCommentText(item.get("comment") == null ? "" : String.valueOf(item.get("comment")));
            row.setReferenceAnswer(item.get("reference_answer") == null ? "" : String.valueOf(item.get("reference_answer")));
            row.setImprovement(item.get("improvement") == null ? "" : String.valueOf(item.get("improvement")));
            row.setQuestionKind(item.get("question_kind") == null ? "" : String.valueOf(item.get("question_kind")));
            evaluationMapper.insert(row);
        }
    }

    @SuppressWarnings("unchecked")
    private void persistWeakPoints(InterviewSession session, Map<String, Object> report) {
        List<Map<String, Object>> weaks = (List<Map<String, Object>>) report.getOrDefault("weakPoints", List.of());
        for (Map<String, Object> item : weaks) {
            String point = String.valueOf(item.get("point_text"));
            RepoSource sessionRepo = session.getRepoId() == null ? null : repoMapper.selectById(session.getRepoId());
            List<Long> repoIds = sessionRepo == null ? List.of(session.getRepoId() == null ? 0L : session.getRepoId())
                    : sameRepoIds(session.getUserId(), sessionRepo);
            WeakPoint existed = weakPointMapper.selectOne(new LambdaQueryWrapper<WeakPoint>()
                    .eq(WeakPoint::getUserId, session.getUserId())
                    .in(WeakPoint::getRepoId, repoIds)
                    .eq(WeakPoint::getPointText, point)
                    .orderByDesc(WeakPoint::getLastSeenAt)
                    .last("LIMIT 1"));
            if (existed == null) {
                WeakPoint row = new WeakPoint();
                row.setUserId(session.getUserId());
                row.setRepoId(session.getRepoId() == null ? 0L : session.getRepoId());
                row.setJobTargetId(session.getJobTargetId());
                row.setTopic(String.valueOf(item.getOrDefault("topic", "")));
                row.setPointText(point);
                try {
                    row.setCodeRef(objectMapper.writeValueAsString(item.get("code_ref")));
                } catch (Exception ex) {
                    row.setCodeRef("{}");
                }
                row.setMissCount(1);
                row.setStatus("待复习");
                row.setLastSeenAt(LocalDateTime.now());
                weakPointMapper.insert(row);
            } else {
                existed.setMissCount(existed.getMissCount() + 1);
                existed.setStatus("待复习");
                existed.setLastSeenAt(LocalDateTime.now());
                weakPointMapper.updateById(existed);
            }
        }
        // 本场覆盖到的旧薄弱点，标成已掌握，下一场就不再优先
        List<Map<String, Object>> evaluations = (List<Map<String, Object>>) report.getOrDefault("evaluations", List.of());
        Set<String> covered = new HashSet<>();
        for (Map<String, Object> item : evaluations) {
            Object points = item.get("covered_points");
            if (points instanceof List<?> list) {
                for (Object p : list) {
                    covered.add(String.valueOf(p));
                }
            }
        }
        RepoSource currentRepo = session.getRepoId() == null ? null : repoMapper.selectById(session.getRepoId());
        List<Long> sameIds = currentRepo == null ? List.of(session.getRepoId() == null ? 0L : session.getRepoId())
                : sameRepoIds(session.getUserId(), currentRepo);
        List<WeakPoint> old = weakPointMapper.selectList(new LambdaQueryWrapper<WeakPoint>()
                .eq(WeakPoint::getUserId, session.getUserId())
                .in(WeakPoint::getRepoId, sameIds)
                .eq(WeakPoint::getStatus, "待复习"));
        for (WeakPoint item : old) {
            if (covered.contains(item.getPointText())) {
                item.setStatus("已掌握");
                weakPointMapper.updateById(item);
            }
        }
    }

    private Map<String, Object> publicQuestion(InterviewQuestion question, boolean finished) {
        if (question == null) {
            return null;
        }
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("turnNo", question.getTurnNo());
        map.put("topic", question.getTopic());
        map.put("questionText", question.getQuestionText());
        map.put("codeRefs", readJson(question.getCodeRefs()));
        map.put("snippet", question.getSnippet());
        map.put("isFollowup", question.getIsFollowup() != null && question.getIsFollowup() == 1);
        map.put("questionKind", question.getQuestionKind());
        map.put("stage", question.getStage());
        boolean codeQuestion = "code".equals(question.getQuestionKind())
                || (question.getCodeRefs() != null && question.getCodeRefs().contains("file"));
        if (!codeQuestion) {
            map.put("codeRefs", List.of());
            map.put("snippet", "");
        }
        // 背景信息（JD 要求、简历写法、对照结论、代码位置）和得分点存在同一列；面试中只给出背景，不给得分点
        Object rubric = readJson(question.getRubricJson());
        if (rubric instanceof Map<?, ?> rubricMap && rubricMap.get("context") != null) {
            map.put("context", rubricMap.get("context"));
        }
        if (finished) {
            map.put("rubric", rubric);
            if (rubric instanceof Map<?, ?> rubricMap && rubricMap.get("reference_answer") != null) {
                map.put("referenceAnswer", rubricMap.get("reference_answer"));
            }
        }
        return map;
    }

    private List<Map<String, Object>> answeredTurns(Long sessionId, List<InterviewTurn> turns) {
        List<Map<String, Object>> list = new ArrayList<>();
        for (InterviewTurn turn : turns) {
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("turnNo", turn.getTurnNo());
            row.put("answerText", turn.getAnswerText());
            InterviewQuestion q = turn.getQuestionId() == null ? null : questionMapper.selectById(turn.getQuestionId());
            if (q == null) {
                q = questionMapper.selectOne(new LambdaQueryWrapper<InterviewQuestion>()
                        .eq(InterviewQuestion::getSessionId, sessionId)
                        .eq(InterviewQuestion::getTurnNo, turn.getTurnNo()));
            }
            if (q != null) {
                row.put("questionText", q.getQuestionText());
                row.put("topic", q.getTopic());
            }
            AnswerEvaluation evaluation = evaluationMapper.selectOne(new LambdaQueryWrapper<AnswerEvaluation>()
                    .eq(AnswerEvaluation::getTurnId, turn.getId()));
            if (evaluation != null) {
                row.put("score", evaluation.getScore());
                row.put("grade", evaluation.getGrade());
            }
            list.add(row);
        }
        return list;
    }

    private List<Map<String, Object>> evaluationsOf(Long sessionId) {
        List<InterviewTurn> turns = turnMapper.selectList(new LambdaQueryWrapper<InterviewTurn>()
                .eq(InterviewTurn::getSessionId, sessionId));
        List<Map<String, Object>> list = new ArrayList<>();
        for (InterviewTurn turn : turns) {
            AnswerEvaluation evaluation = evaluationMapper.selectOne(new LambdaQueryWrapper<AnswerEvaluation>()
                    .eq(AnswerEvaluation::getTurnId, turn.getId()));
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("turnNo", turn.getTurnNo());
            row.put("answerText", turn.getAnswerText());
            row.put("evaluation", evaluation);
            list.add(row);
        }
        return list;
    }

    private Map<String, Object> gapMap(GapItem gap) {
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("requirement", gap.getRequirementText());
        map.put("status", gap.getStatus());
        Object evidence = readJson(gap.getCodeEvidence());
        if (evidence instanceof Map<?, ?> packed) {
            map.put("code_evidence", packed.get("items"));
            map.put("compare_evidence", packed.get("compare"));
        } else {
            map.put("code_evidence", evidence);
            map.put("compare_evidence", List.of());
        }
        map.put("note", gap.getNote());
        map.put("resume_evidence", gap.getResumeEvidence());
        return map;
    }

    private Map<String, Object> weakMap(WeakPoint weak) {
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("topic", weak.getTopic());
        map.put("point_text", weak.getPointText());
        map.put("status", weak.getStatus());
        map.put("code_ref", readJson(weak.getCodeRef()));
        return map;
    }

    public InterviewSession pause(Long userId, Long sessionId) {
        InterviewSession session = accessService.requireSession(userId, sessionId);
        if (!"WAITING_ANSWER".equals(session.getStatus())) {
            throw new IllegalArgumentException("只有等待回答时可以暂停");
        }
        session.setStatus("PAUSED");
        session.setUpdatedAt(LocalDateTime.now());
        sessionMapper.updateById(session);
        return session;
    }

    public InterviewSession resumePaused(Long userId, Long sessionId) {
        InterviewSession session = accessService.requireSession(userId, sessionId);
        if (!"PAUSED".equals(session.getStatus())) {
            throw new IllegalArgumentException("当前场次没有暂停");
        }
        session.setStatus("WAITING_ANSWER");
        session.setUpdatedAt(LocalDateTime.now());
        sessionMapper.updateById(session);
        return session;
    }

    public List<Map<String, Object>> history(Long userId, Long targetId, String status, String interviewType) {
        LambdaQueryWrapper<InterviewSession> query = new LambdaQueryWrapper<InterviewSession>()
                .eq(InterviewSession::getUserId, userId)
                .orderByDesc(InterviewSession::getId);
        if (targetId != null) {
            query.eq(InterviewSession::getJobTargetId, targetId);
        }
        if (status != null && !status.isBlank()) {
            query.eq(InterviewSession::getStatus, status);
        }
        if (interviewType != null && !interviewType.isBlank()) {
            query.eq(InterviewSession::getInterviewType, interviewType);
        }
        List<InterviewSession> rows = sessionMapper.selectList(query);
        List<Map<String, Object>> list = new ArrayList<>();
        for (InterviewSession row : rows) {
            JobTarget target = targetMapper.selectById(row.getJobTargetId());
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("id", row.getId());
            item.put("targetId", row.getJobTargetId());
            item.put("targetTitle", target == null ? "" : target.getTitle());
            item.put("status", row.getStatus());
            item.put("grade", row.getGrade());
            item.put("totalScore", row.getTotalScore());
            item.put("modelMode", row.getModelMode());
            item.put("interviewType", row.getInterviewType());
            item.put("difficulty", row.getDifficulty());
            item.put("useRepo", row.getUseRepo());
            item.put("createdAt", row.getCreatedAt());
            list.add(item);
        }
        return list;
    }

    public Map<String, Object> replay(Long userId, Long sessionId) {
        InterviewSession session = accessService.requireSession(userId, sessionId);
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("session", session);
        map.put("turns", replayOf(sessionId));
        if ("FINISHED".equals(session.getStatus())) {
            map.put("report", readJson(session.getReportJson()));
        }
        return map;
    }

    public String exportMarkdown(Long userId, Long sessionId) {
        InterviewSession session = accessService.requireSession(userId, sessionId);
        if (!"FINISHED".equals(session.getStatus())) {
            throw new IllegalArgumentException("面试结束后才能导出报告");
        }
        StringBuilder md = new StringBuilder();
        md.append("# 面码复盘报告\n\n");
        md.append("- 总分：").append(session.getTotalScore() == null ? "无法评分" : session.getTotalScore()).append("\n");
        md.append("- 等级：").append(session.getGrade() == null ? "" : session.getGrade()).append("\n");
        md.append("- 类型：").append(session.getInterviewType() == null ? "" : session.getInterviewType()).append("\n\n");
        Object report = readJson(session.getReportJson());
        if (report instanceof Map<?, ?> reportMap && reportMap.get("dimensions") instanceof Map<?, ?> dims) {
            md.append("## 分维度评分\n\n");
            md.append("- 技术正确性：").append(java.util.Objects.toString(dims.get("technical"), "暂无")).append("\n");
            md.append("- 表达结构：").append(java.util.Objects.toString(dims.get("expression"), "暂无")).append("\n");
            md.append("- 项目理解：").append(java.util.Objects.toString(dims.get("project"), "暂无")).append("\n");
            md.append("- 岗位匹配：").append(java.util.Objects.toString(dims.get("jobMatch"), "暂无")).append("\n\n");
        }
        md.append("## 逐题回放\n\n");
        for (Map<String, Object> turn : replayOf(sessionId)) {
            md.append("### 第 ").append(turn.get("turnNo")).append(" 轮\n\n");
            md.append("题目：").append(turn.getOrDefault("questionText", "")).append("\n\n");
            md.append("回答：").append(turn.getOrDefault("answerText", "")).append("\n\n");
            md.append("得分：").append(turn.getOrDefault("score", "无法评分")).append(" · ")
                    .append(turn.getOrDefault("grade", "")).append("\n\n");
            if (turn.get("comment") != null) {
                md.append("点评：").append(turn.get("comment")).append("\n\n");
            }
            if (turn.get("referenceAnswer") != null && !String.valueOf(turn.get("referenceAnswer")).isBlank()) {
                md.append("参考答案：").append(turn.get("referenceAnswer")).append("\n\n");
            }
            if (turn.get("improvement") != null && !String.valueOf(turn.get("improvement")).isBlank()) {
                md.append("改进建议：").append(turn.get("improvement")).append("\n\n");
            }
        }
        return md.toString();
    }

    public Map<String, Object> practice(LoginUser user, Long weakId, String answerText) {
        if (answerText == null || answerText.isBlank()) {
            throw new IllegalArgumentException("请先写下练习回答");
        }
        WeakPoint weak = weakPointMapper.selectById(weakId);
        if (weak == null || !user.getId().equals(weak.getUserId())) {
            throw new IllegalArgumentException("薄弱点不存在");
        }
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("pointText", weak.getPointText());
        payload.put("topic", weak.getTopic());
        payload.put("answerText", answerText);
        Map<String, Object> scored = agentClient.practiceWeak(payload);
        WeakPractice row = new WeakPractice();
        row.setUserId(user.getId());
        row.setWeakPointId(weakId);
        row.setAnswerText(answerText);
        Object score = scored.get("score");
        row.setScore(score == null || "null".equals(String.valueOf(score)) ? null : new BigDecimal(String.valueOf(score)));
        row.setGrade(scored.get("grade") == null ? null : String.valueOf(scored.get("grade")));
        boolean mastered = Boolean.TRUE.equals(scored.get("mastered"))
                || (row.getScore() != null && row.getScore().doubleValue() >= 6);
        row.setMastered(mastered ? 1 : 0);
        row.setCommentText(scored.get("comment") == null ? "" : String.valueOf(scored.get("comment")));
        row.setCreatedAt(LocalDateTime.now());
        practiceMapper.insert(row);
        weak.setPracticeCount((weak.getPracticeCount() == null ? 0 : weak.getPracticeCount()) + 1);
        weak.setLastPracticeScore(row.getScore());
        if (mastered) {
            weak.setStatus("已掌握");
        }
        weak.setLastSeenAt(LocalDateTime.now());
        weakPointMapper.updateById(weak);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("practice", row);
        result.put("weakPoint", weak);
        result.put("evaluation", scored);
        return result;
    }

    public List<WeakPractice> practices(Long userId, Long weakId) {
        WeakPoint weak = weakPointMapper.selectById(weakId);
        if (weak == null || !userId.equals(weak.getUserId())) {
            throw new IllegalArgumentException("薄弱点不存在");
        }
        return practiceMapper.selectList(new LambdaQueryWrapper<WeakPractice>()
                .eq(WeakPractice::getWeakPointId, weakId)
                .orderByDesc(WeakPractice::getId));
    }

    private List<Map<String, Object>> replayOf(Long sessionId) {
        List<InterviewQuestion> questions = questionMapper.selectList(new LambdaQueryWrapper<InterviewQuestion>()
                .eq(InterviewQuestion::getSessionId, sessionId)
                .orderByAsc(InterviewQuestion::getTurnNo));
        List<Map<String, Object>> list = new ArrayList<>();
        for (InterviewQuestion question : questions) {
            InterviewTurn turn = turnMapper.selectOne(new LambdaQueryWrapper<InterviewTurn>()
                    .eq(InterviewTurn::getSessionId, sessionId)
                    .eq(InterviewTurn::getTurnNo, question.getTurnNo()));
            AnswerEvaluation evaluation = turn == null ? null : evaluationMapper.selectOne(
                    new LambdaQueryWrapper<AnswerEvaluation>().eq(AnswerEvaluation::getTurnId, turn.getId()));
            Map<String, Object> row = new LinkedHashMap<>();
            row.put("turnNo", question.getTurnNo());
            row.put("topic", question.getTopic());
            row.put("questionText", question.getQuestionText());
            row.put("questionKind", question.getQuestionKind());
            row.put("stage", question.getStage());
            row.put("isFollowup", question.getIsFollowup() != null && question.getIsFollowup() == 1);
            boolean codeQuestion = "code".equals(question.getQuestionKind());
            row.put("codeRefs", codeQuestion ? readJson(question.getCodeRefs()) : List.of());
            row.put("answerText", turn == null ? "" : turn.getAnswerText());
            if (evaluation != null) {
                row.put("score", evaluation.getScore());
                row.put("grade", evaluation.getGrade());
                row.put("comment", evaluation.getCommentText());
                row.put("referenceAnswer", evaluation.getReferenceAnswer());
                row.put("improvement", evaluation.getImprovement());
                row.put("missedPoints", readJson(evaluation.getMissedPoints()));
                if (codeQuestion) {
                    row.put("incorrectClaims", readJson(evaluation.getIncorrectClaims()));
                    row.put("unknownIdentifiers", readJson(evaluation.getUnknownIdentifiers()));
                }
            }
            list.add(row);
        }
        return list;
    }

    private Map<String, Object> historyCompare(Long userId, InterviewSession session) {
        List<InterviewSession> previous = sessionMapper.selectList(new LambdaQueryWrapper<InterviewSession>()
                .eq(InterviewSession::getUserId, userId)
                .eq(InterviewSession::getStatus, "FINISHED")
                .ne(InterviewSession::getId, session.getId())
                .orderByDesc(InterviewSession::getId)
                .last("LIMIT 5"));
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("currentScore", session.getTotalScore());
        List<Map<String, Object>> items = new ArrayList<>();
        for (InterviewSession row : previous) {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("id", row.getId());
            item.put("totalScore", row.getTotalScore());
            item.put("grade", row.getGrade());
            item.put("createdAt", row.getCreatedAt());
            items.add(item);
        }
        map.put("previous", items);
        if (!previous.isEmpty() && session.getTotalScore() != null && previous.get(0).getTotalScore() != null) {
            map.put("delta", session.getTotalScore().subtract(previous.get(0).getTotalScore()));
        }
        return map;
    }

    private boolean truthy(Object value) {
        if (value == null) {
            return false;
        }
        if (value instanceof Boolean b) {
            return b;
        }
        String text = String.valueOf(value);
        return "true".equalsIgnoreCase(text) || "1".equals(text) || "yes".equalsIgnoreCase(text);
    }

    private String textOr(Object value, String fallback) {
        if (value == null || String.valueOf(value).isBlank()) {
            return fallback;
        }
        return String.valueOf(value).trim();
    }

    private int intOr(Object value, int fallback) {
        if (value == null || String.valueOf(value).isBlank()) {
            return fallback;
        }
        try {
            return Integer.parseInt(String.valueOf(value));
        } catch (NumberFormatException ex) {
            return fallback;
        }
    }

    private Object readJson(String text) {
        if (text == null || text.isBlank()) {
            return null;
        }
        try {
            return objectMapper.readValue(text, new TypeReference<Object>() {});
        } catch (Exception ex) {
            return text;
        }
    }
}
