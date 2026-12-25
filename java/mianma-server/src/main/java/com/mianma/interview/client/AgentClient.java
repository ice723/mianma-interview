package com.mianma.interview.client;

import com.mianma.server.TraceContext;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpEntity;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestTemplate;

import java.net.ConnectException;
import java.net.UnknownHostException;
import java.util.Map;

/**
 * 调用 Python Agent。
 * 优先走 OpenFeign。读操作失败可以重试；写操作只有在连接根本没建立时才改走兜底 HTTP，
 * 避免超时后把解析或回答再提交一次。超时由 Feign 和 RestTemplate 共同限制。
 */
@Component
public class AgentClient {
    private static final Logger log = LoggerFactory.getLogger(AgentClient.class);
    private final AgentFeignClient feign;
    private final AgentGuard guard;
    private final RestTemplate restTemplate;
    private final String baseUrl;
    private final String internalToken;

    public AgentClient(AgentFeignClient feign, AgentGuard guard,
                       @Value("${mianma.agent-base-url}") String baseUrl,
                       @Value("${mianma.internal-token}") String internalToken) {
        this.feign = feign;
        this.guard = guard;
        this.baseUrl = baseUrl;
        this.internalToken = internalToken;
        SimpleClientHttpRequestFactory factory = new SimpleClientHttpRequestFactory();
        factory.setConnectTimeout(3000);
        factory.setReadTimeout(180000);
        this.restTemplate = new RestTemplate(factory);
    }

    public Map<String, Object> health() {
        return guard.read(() -> {
            try {
                return feign.health();
            } catch (Exception ex) {
                log.warn("Feign 健康检查失败，改走兜底：{}", ex.getMessage());
                return get("/health");
            }
        });
    }

    public Map<String, Object> parseRepo(Map<String, Object> payload) {
        return write(() -> feign.parseRepo(internalToken, TraceContext.getOrCreate(), payload),
                () -> post("/internal/repos/parse", payload));
    }

    public Map<String, Object> analyze(Map<String, Object> payload) {
        return write(() -> feign.analyze(internalToken, TraceContext.getOrCreate(), payload),
                () -> post("/internal/analyze", payload));
    }

    public void startInterview(Map<String, Object> payload) {
        write(() -> feign.startInterview(internalToken, TraceContext.getOrCreate(), payload),
                () -> post("/internal/interviews/start", payload));
    }

    public void resume(String threadId, Map<String, Object> payload) {
        write(() -> feign.resume(threadId, internalToken, TraceContext.getOrCreate(), payload),
                () -> post("/internal/interviews/" + threadId + "/resume", payload));
    }

    public Map<String, Object> analyzeResume(Map<String, Object> payload) {
        return write(() -> feign.analyzeResume(internalToken, TraceContext.getOrCreate(), payload),
                () -> post("/internal/resumes/analyze", payload));
    }

    public Map<String, Object> practiceWeak(Map<String, Object> payload) {
        return write(() -> feign.practiceWeak(internalToken, TraceContext.getOrCreate(), payload),
                () -> post("/internal/weak-points/practice", payload));
    }

    public Map<String, Object> getInterview(String threadId) {
        return guard.read(() -> {
            try {
                return feign.getInterview(threadId, internalToken, TraceContext.getOrCreate());
            } catch (Exception ex) {
                log.warn("Feign 查询面试失败，改走兜底：{}", ex.getMessage());
                return get("/internal/interviews/" + threadId);
            }
        });
    }

    private <T> T write(java.util.function.Supplier<T> primary, java.util.function.Supplier<T> fallback) {
        return guard.write(() -> {
            try {
                return primary.get();
            } catch (Exception ex) {
                if (!connectionFailed(ex)) {
                    throw new IllegalStateException("智能体服务调用失败：" + ex.getMessage(), ex);
                }
                log.warn("Feign 未能连上 Agent，改走兜底 {}：{}", baseUrl, ex.getMessage());
                try {
                    return fallback.get();
                } catch (Exception fallbackEx) {
                    throw new IllegalStateException("智能体服务暂时不可用：" + fallbackEx.getMessage(), fallbackEx);
                }
            }
        });
    }

    public static boolean connectionFailed(Throwable error) {
        Throwable current = error;
        while (current != null) {
            if (current instanceof ConnectException || current instanceof UnknownHostException) {
                return true;
            }
            if (current instanceof ResourceAccessException && current.getCause() instanceof ConnectException) {
                return true;
            }
            String message = current.getMessage() == null ? "" : current.getMessage();
            if (message.contains("Connection refused") || message.contains("Failed to connect")
                    || message.contains("UnknownHost")) {
                return true;
            }
            current = current.getCause();
        }
        return false;
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> post(String path, Map<String, Object> payload) {
        HttpHeaders headers = headers();
        headers.setContentType(MediaType.APPLICATION_JSON);
        Map<?, ?> body = restTemplate.postForEntity(baseUrl + path, new HttpEntity<>(payload, headers), Map.class).getBody();
        return body == null ? Map.of() : (Map<String, Object>) body;
    }

    @SuppressWarnings("unchecked")
    private Map<String, Object> get(String path) {
        Map<?, ?> body = restTemplate.exchange(baseUrl + path, org.springframework.http.HttpMethod.GET,
                new HttpEntity<>(headers()), Map.class).getBody();
        return body == null ? Map.of() : (Map<String, Object>) body;
    }

    private HttpHeaders headers() {
        HttpHeaders headers = new HttpHeaders();
        headers.set("X-Internal-Token", internalToken);
        headers.set(TraceContext.HEADER, TraceContext.getOrCreate());
        return headers;
    }
}
