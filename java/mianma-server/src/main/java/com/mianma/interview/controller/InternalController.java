package com.mianma.interview.controller;

import com.mianma.common.api.ApiResponse;
import com.mianma.interview.service.InterviewService;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

/** 仅供 Agent 回调。必须带内部令牌。 */
@RestController
@RequestMapping("/internal")
public class InternalController {
    private final InterviewService interviewService;
    private final String internalToken;

    public InternalController(InterviewService interviewService,
                              @Value("${mianma.internal-token}") String internalToken) {
        this.interviewService = interviewService;
        this.internalToken = internalToken;
    }

    @PostMapping("/sessions/{id}/waiting")
    public ApiResponse<Void> waiting(@RequestHeader("X-Internal-Token") String token,
                                     @PathVariable Long id, @RequestBody Map<String, Object> body) {
        deny(token);
        interviewService.onWaiting(id, body);
        return ApiResponse.ok(null);
    }

    @PostMapping("/sessions/{id}/complete")
    public ApiResponse<Void> complete(@RequestHeader("X-Internal-Token") String token,
                                      @PathVariable Long id, @RequestBody Map<String, Object> body) {
        deny(token);
        interviewService.onComplete(id, body);
        return ApiResponse.ok(null);
    }

    @PostMapping("/runs/trace")
    public ApiResponse<Void> trace(@RequestHeader("X-Internal-Token") String token,
                                   @RequestBody Map<String, Object> body) {
        deny(token);
        interviewService.onTrace(body);
        return ApiResponse.ok(null);
    }

    private void deny(String token) {
        if (!internalToken.equals(token)) {
            throw new IllegalArgumentException("内部令牌无效");
        }
    }
}
