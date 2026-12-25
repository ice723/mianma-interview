package com.mianma.interview.client;

import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;

import java.util.Map;

/**
 * 声明式调用 Python Agent。
 * V1 不用 Nacos，url 指向固定地址，超时在 application.yml 里配置。
 */
@FeignClient(name = "mianma-agent", url = "${mianma.agent-base-url}")
public interface AgentFeignClient {

    @GetMapping("/health")
    Map<String, Object> health();

    @PostMapping("/internal/repos/parse")
    Map<String, Object> parseRepo(@RequestHeader("X-Internal-Token") String token,
                                  @RequestHeader("X-Trace-Id") String traceId,
                                  @RequestBody Map<String, Object> payload);

    @PostMapping("/internal/analyze")
    Map<String, Object> analyze(@RequestHeader("X-Internal-Token") String token,
                                @RequestHeader("X-Trace-Id") String traceId,
                                @RequestBody Map<String, Object> payload);

    @PostMapping("/internal/interviews/start")
    Map<String, Object> startInterview(@RequestHeader("X-Internal-Token") String token,
                                       @RequestHeader("X-Trace-Id") String traceId,
                                       @RequestBody Map<String, Object> payload);

    @PostMapping("/internal/interviews/{threadId}/resume")
    Map<String, Object> resume(@PathVariable("threadId") String threadId,
                               @RequestHeader("X-Internal-Token") String token,
                               @RequestHeader("X-Trace-Id") String traceId,
                               @RequestBody Map<String, Object> payload);

    @GetMapping("/internal/interviews/{threadId}")
    Map<String, Object> getInterview(@PathVariable("threadId") String threadId,
                                     @RequestHeader("X-Internal-Token") String token,
                                     @RequestHeader("X-Trace-Id") String traceId);

    @PostMapping("/internal/resumes/analyze")
    Map<String, Object> analyzeResume(@RequestHeader("X-Internal-Token") String token,
                                      @RequestHeader("X-Trace-Id") String traceId,
                                      @RequestBody Map<String, Object> payload);

    @PostMapping("/internal/weak-points/practice")
    Map<String, Object> practiceWeak(@RequestHeader("X-Internal-Token") String token,
                                     @RequestHeader("X-Trace-Id") String traceId,
                                     @RequestBody Map<String, Object> payload);
}
