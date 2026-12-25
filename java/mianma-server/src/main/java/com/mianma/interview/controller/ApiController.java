package com.mianma.interview.controller;

import com.mianma.common.api.ApiResponse;
import com.mianma.common.security.LoginUser;
import com.mianma.interview.client.AgentClient;
import com.mianma.interview.entity.InterviewSession;
import com.mianma.interview.entity.JobTarget;
import com.mianma.interview.entity.RunTrace;
import com.mianma.interview.service.InterviewService;
import com.mianma.interview.service.ResumeService;
import com.mianma.interview.service.TargetService;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.http.MediaType;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

@RestController
public class ApiController {
    private final TargetService targetService;
    private final InterviewService interviewService;
    private final ResumeService resumeService;
    private final AgentClient agentClient;
    private final ExecutorService ssePool = Executors.newCachedThreadPool();

    public ApiController(TargetService targetService, InterviewService interviewService,
                         ResumeService resumeService, AgentClient agentClient) {
        this.targetService = targetService;
        this.interviewService = interviewService;
        this.resumeService = resumeService;
        this.agentClient = agentClient;
    }

    @GetMapping("/api/meta")
    public ApiResponse<Map<String, Object>> meta() {
        Map<String, Object> health;
        try {
            health = agentClient.health();
        } catch (Exception ex) {
            health = Map.of("status", "DOWN", "modelMode", "unknown");
        }
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("modelMode", health.getOrDefault("modelMode", "unknown"));
        map.put("agentStatus", health.getOrDefault("status", "DOWN"));
        return ApiResponse.ok(map);
    }

    @GetMapping("/api/targets")
    public ApiResponse<List<JobTarget>> targets(HttpServletRequest request) {
        return ApiResponse.ok(targetService.list(current(request).getId()));
    }

    @PostMapping("/api/targets")
    public ApiResponse<JobTarget> create(HttpServletRequest request,
                                         @RequestParam String title,
                                         @RequestParam String jdText,
                                         @RequestParam(required = false) String resumeText,
                                         @RequestParam(required = false) MultipartFile resumeFile,
                                         @RequestParam(required = false) String repoUrl,
                                         @RequestParam(required = false) MultipartFile repoZip,
                                         @RequestParam(required = false) Long resumeId) {
        return ApiResponse.ok(targetService.create(current(request), title, jdText, resumeText, resumeFile, repoUrl, repoZip, resumeId));
    }

    @GetMapping("/api/targets/{id}")
    public ApiResponse<Map<String, Object>> target(HttpServletRequest request, @PathVariable Long id) {
        return ApiResponse.ok(targetService.detail(current(request).getId(), id));
    }

    @GetMapping("/api/targets/{id}/sessions")
    public ApiResponse<List<Map<String, Object>>> sessions(HttpServletRequest request, @PathVariable Long id) {
        return ApiResponse.ok(interviewService.sessions(current(request).getId(), id));
    }

    @PostMapping("/api/targets/{id}/interviews")
    public ApiResponse<InterviewSession> start(HttpServletRequest request, @PathVariable Long id,
                                               @RequestBody(required = false) Map<String, Object> body) {
        return ApiResponse.ok(interviewService.start(current(request), id, body == null ? Map.of() : body));
    }

    @GetMapping("/api/interviews/{id}")
    public ApiResponse<Map<String, Object>> interview(HttpServletRequest request, @PathVariable Long id) {
        return ApiResponse.ok(interviewService.view(current(request).getId(), id));
    }

    @PostMapping("/api/interviews/{id}/answers")
    public ApiResponse<Map<String, Object>> answer(HttpServletRequest request, @PathVariable Long id,
                                                   @RequestBody Map<String, Object> body) {
        Integer turnNo = body.get("turnNo") == null ? null : Integer.valueOf(String.valueOf(body.get("turnNo")));
        String answer = body.get("answerText") == null ? "" : String.valueOf(body.get("answerText"));
        String action = body.get("action") == null ? "" : String.valueOf(body.get("action"));
        return ApiResponse.ok(interviewService.submit(current(request), id, turnNo, answer, action));
    }

    @PostMapping("/api/interviews/{id}/pause")
    public ApiResponse<?> pause(HttpServletRequest request, @PathVariable Long id) {
        return ApiResponse.ok(interviewService.pause(current(request).getId(), id));
    }

    @PostMapping("/api/interviews/{id}/continue")
    public ApiResponse<?> resumePaused(HttpServletRequest request, @PathVariable Long id) {
        return ApiResponse.ok(interviewService.resumePaused(current(request).getId(), id));
    }

    @GetMapping("/api/interviews")
    public ApiResponse<?> history(HttpServletRequest request,
                                  @RequestParam(required = false) Long targetId,
                                  @RequestParam(required = false) String status,
                                  @RequestParam(required = false) String interviewType) {
        return ApiResponse.ok(interviewService.history(current(request).getId(), targetId, status, interviewType));
    }

    @GetMapping("/api/interviews/{id}/replay")
    public ApiResponse<?> replay(HttpServletRequest request, @PathVariable Long id) {
        return ApiResponse.ok(interviewService.replay(current(request).getId(), id));
    }

    @GetMapping("/api/interviews/{id}/export")
    public void export(HttpServletRequest request, HttpServletResponse response, @PathVariable Long id) throws Exception {
        String markdown = interviewService.exportMarkdown(current(request).getId(), id);
        response.setContentType("text/markdown;charset=UTF-8");
        response.setHeader("Content-Disposition", "attachment; filename=interview-" + id + ".md");
        response.getWriter().write(markdown);
    }

    @GetMapping("/api/resumes")
    public ApiResponse<?> resumes(HttpServletRequest request) {
        return ApiResponse.ok(resumeService.list(current(request).getId()));
    }

    @PostMapping("/api/resumes")
    public ApiResponse<?> saveResume(HttpServletRequest request,
                                     @RequestParam(required = false) String title,
                                     @RequestParam(required = false) String resumeText,
                                     @RequestParam(required = false) String jdText,
                                     @RequestParam(required = false) MultipartFile resumeFile) {
        return ApiResponse.ok(resumeService.save(current(request), title, resumeText, resumeFile, jdText));
    }

    @GetMapping("/api/resumes/{id}")
    public ApiResponse<?> resumeDetail(HttpServletRequest request, @PathVariable Long id) {
        return ApiResponse.ok(resumeService.detail(current(request).getId(), id));
    }

    @PostMapping("/api/resumes/{id}/analyze")
    public ApiResponse<?> reanalyze(HttpServletRequest request, @PathVariable Long id,
                                    @RequestParam(required = false) String jdText) {
        return ApiResponse.ok(resumeService.reanalyze(current(request).getId(), id, jdText));
    }

    @PostMapping("/api/weak-points/{id}/practice")
    public ApiResponse<?> practice(HttpServletRequest request, @PathVariable Long id,
                                   @RequestBody Map<String, Object> body) {
        String answer = body.get("answerText") == null ? "" : String.valueOf(body.get("answerText"));
        return ApiResponse.ok(interviewService.practice(current(request), id, answer));
    }

    @GetMapping("/api/weak-points/{id}/practices")
    public ApiResponse<?> practices(HttpServletRequest request, @PathVariable Long id) {
        return ApiResponse.ok(interviewService.practices(current(request).getId(), id));
    }

    @GetMapping("/api/weak-points")
    public ApiResponse<?> weak(HttpServletRequest request) {
        return ApiResponse.ok(interviewService.weakPoints(current(request).getId()));
    }

    @GetMapping("/api/interviews/{id}/trace")
    public ApiResponse<List<RunTrace>> trace(HttpServletRequest request, @PathVariable Long id) {
        return ApiResponse.ok(interviewService.traces(current(request).getId(), id));
    }

    @GetMapping(value = "/api/interviews/{id}/events", produces = MediaType.TEXT_EVENT_STREAM_VALUE)
    public SseEmitter events(HttpServletRequest request, @PathVariable Long id) {
        Long userId = current(request).getId();
        SseEmitter emitter = new SseEmitter(0L);
        ssePool.submit(() -> {
            int lastSeq = 0;
            try {
                emitter.send(SseEmitter.event().name("ready").data("{}"));
                for (int i = 0; i < 900; i++) {
                    List<RunTrace> traces = interviewService.traces(userId, id);
                    for (RunTrace item : traces) {
                        if (item.getSeq() != null && item.getSeq() > lastSeq) {
                            emitter.send(SseEmitter.event().name("step").data(item.getTitle()));
                            lastSeq = item.getSeq();
                        }
                    }
                    Map<String, Object> view = interviewService.view(userId, id);
                    InterviewSession session = (InterviewSession) view.get("session");
                    if ("WAITING_ANSWER".equals(session.getStatus()) || "FINISHED".equals(session.getStatus())
                            || "FAILED".equals(session.getStatus())) {
                        emitter.send(SseEmitter.event().name("status").data(session.getStatus()));
                        if ("FINISHED".equals(session.getStatus()) || "FAILED".equals(session.getStatus())) {
                            emitter.complete();
                            return;
                        }
                    }
                    Thread.sleep(500);
                }
                emitter.complete();
            } catch (Exception ex) {
                emitter.completeWithError(ex);
            }
        });
        return emitter;
    }

    private LoginUser current(HttpServletRequest request) {
        LoginUser user = new LoginUser();
        String id = request.getHeader("X-User-Id");
        if (id == null) {
            throw new IllegalArgumentException("缺少登录用户");
        }
        user.setId(Long.parseLong(id));
        user.setUsername(request.getHeader("X-Username"));
        user.setDisplayName(request.getHeader("X-Display-Name"));
        user.setRole(request.getHeader("X-User-Role"));
        return user;
    }
}
