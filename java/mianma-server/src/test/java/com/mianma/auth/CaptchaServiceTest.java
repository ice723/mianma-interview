package com.mianma.auth;

import com.mianma.auth.service.CaptchaService;
import org.junit.jupiter.api.Test;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;

import static org.junit.jupiter.api.Assertions.*;

class CaptchaServiceTest {
    @Test
    void consumeAcceptsMatchingCodeOnce() {
        CaptchaService service = new CaptchaService(120, Clock.systemUTC());
        CaptchaService.Issued issued = service.issue();
        assertEquals(4, issued.code().length());
        assertNotNull(issued.imageBase64());
        assertTrue(issued.imageBase64().length() > 20);
        assertTrue(service.consume(issued.captchaId(), issued.code().toLowerCase()));
        assertFalse(service.consume(issued.captchaId(), issued.code()));
    }

    @Test
    void wrongOrMissingCaptchaFails() {
        CaptchaService service = new CaptchaService(120, Clock.systemUTC());
        CaptchaService.Issued issued = service.issue();
        assertFalse(service.consume(issued.captchaId(), "!!!!"));
        assertFalse(service.consume(null, "ABCD"));
        assertFalse(service.consume("missing", "ABCD"));
    }

    @Test
    void expiredCaptchaFails() {
        MutableClock clock = new MutableClock(Instant.parse("2026-01-01T00:00:00Z"));
        CaptchaService service = new CaptchaService(2, clock);
        CaptchaService.Issued issued = service.issue();
        clock.plusSeconds(3);
        assertFalse(service.consume(issued.captchaId(), issued.code()));
    }

    @Test
    void refreshCreatesIndependentCaptcha() {
        CaptchaService service = new CaptchaService(120, Clock.systemUTC());
        CaptchaService.Issued first = service.issue();
        CaptchaService.Issued second = service.issue();
        assertNotEquals(first.captchaId(), second.captchaId());
        assertTrue(service.consume(second.captchaId(), second.code()));
        assertTrue(service.consume(first.captchaId(), first.code()));
    }

    private static final class MutableClock extends Clock {
        private Instant instant;

        private MutableClock(Instant instant) {
            this.instant = instant;
        }

        void plusSeconds(long seconds) {
            instant = instant.plusSeconds(seconds);
        }

        @Override
        public ZoneOffset getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(java.time.ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return instant;
        }

        @Override
        public long millis() {
            return instant.toEpochMilli();
        }
    }
}
