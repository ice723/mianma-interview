package com.mianma.interview.client;

import io.github.resilience4j.circuitbreaker.CallNotPermittedException;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreakerConfig;
import io.github.resilience4j.retry.Retry;
import io.github.resilience4j.retry.RetryConfig;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

import java.time.Duration;
import java.util.function.Supplier;

/**
 * 调用 Python 的保护。
 * 读操作（健康检查、查询面试快照）失败可以重试。
 * 写操作（解析、出题、提交回答）不重试，避免重复解析或重复推进一轮。
 * 连续失败达到阈值后熔断，直接返回，不再打到已经不可用的 Agent。
 */
@Component
public class AgentGuard {
    private final CircuitBreaker readBreaker;
    private final CircuitBreaker writeBreaker;
    private final Retry readRetry;

    @Autowired
    public AgentGuard(@Value("${mianma.agent-circuit-failures:4}") int failures,
                      @Value("${mianma.agent-circuit-open-seconds:20}") int openSeconds) {
        this(failures, failures, openSeconds, 2);
    }

    AgentGuard(int readFailures, int writeFailures, int openSeconds, int readAttempts) {
        CircuitBreakerConfig readConfig = breakerConfig(readFailures, openSeconds);
        CircuitBreakerConfig writeConfig = breakerConfig(writeFailures, openSeconds);
        this.readBreaker = CircuitBreaker.of("agent-read", readConfig);
        this.writeBreaker = CircuitBreaker.of("agent-write", writeConfig);
        this.readRetry = Retry.of("agent-read", RetryConfig.custom()
                .maxAttempts(Math.max(1, readAttempts))
                .waitDuration(Duration.ofMillis(150))
                .build());
    }

    public static AgentGuard forTest(int failures, int openSeconds) {
        return new AgentGuard(failures, failures, openSeconds, 2);
    }

    public <T> T read(Supplier<T> call) {
        Supplier<T> decorated = CircuitBreaker.decorateSupplier(readBreaker,
                Retry.decorateSupplier(readRetry, call));
        return invoke(decorated);
    }

    public <T> T write(Supplier<T> call) {
        return invoke(CircuitBreaker.decorateSupplier(writeBreaker, call));
    }

    public String readState() {
        return readBreaker.getState().name();
    }

    public String writeState() {
        return writeBreaker.getState().name();
    }

    private <T> T invoke(Supplier<T> call) {
        try {
            return call.get();
        } catch (CallNotPermittedException ex) {
            throw new IllegalStateException("智能体服务熔断中，请稍后再试", ex);
        }
    }

    private static CircuitBreakerConfig breakerConfig(int failures, int openSeconds) {
        int window = Math.max(2, failures);
        return CircuitBreakerConfig.custom()
                .slidingWindowType(CircuitBreakerConfig.SlidingWindowType.COUNT_BASED)
                .slidingWindowSize(window)
                .minimumNumberOfCalls(window)
                .failureRateThreshold(50)
                .waitDurationInOpenState(Duration.ofSeconds(Math.max(1, openSeconds)))
                .permittedNumberOfCallsInHalfOpenState(1)
                .build();
    }
}
