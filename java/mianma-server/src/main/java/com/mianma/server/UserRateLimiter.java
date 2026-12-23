package com.mianma.server;

import org.springframework.stereotype.Component;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * 单机固定窗口限流。按“身份 + 分钟”计数，不引入 Redis。
 * 登录按 IP，会触发模型或仓库解析的接口按用户。
 */
@Component
public class UserRateLimiter {
    private final Map<String, AtomicInteger> counters = new ConcurrentHashMap<>();

    public boolean tryAcquire(String bucket, String identity, int limitPerMinute) {
        if (limitPerMinute <= 0) {
            return true;
        }
        long minute = System.currentTimeMillis() / 60000;
        String key = bucket + ":" + identity + ":" + minute;
        int count = counters.computeIfAbsent(key, ignored -> new AtomicInteger()).incrementAndGet();
        if (counters.size() > 5000) {
            counters.clear();
        }
        return count <= limitPerMinute;
    }
}
