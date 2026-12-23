package com.mianma.interview;

import com.mianma.interview.client.AgentClient;
import com.mianma.interview.client.AgentGuard;
import org.junit.jupiter.api.Test;

import java.net.ConnectException;
import java.util.concurrent.atomic.AtomicInteger;

import static org.junit.jupiter.api.Assertions.*;

class AgentGuardTest {

    @Test
    void readRetriesButWriteDoesNot() {
        AgentGuard guard = AgentGuard.forTest(8, 20);
        AtomicInteger reads = new AtomicInteger();
        String value = guard.read(() -> {
            if (reads.incrementAndGet() == 1) {
                throw new IllegalStateException("暂时失败");
            }
            return "ok";
        });
        assertEquals("ok", value);
        assertEquals(2, reads.get());

        AtomicInteger writes = new AtomicInteger();
        assertThrows(IllegalStateException.class, () -> guard.write(() -> {
            writes.incrementAndGet();
            throw new IllegalStateException("写失败");
        }));
        assertEquals(1, writes.get());
    }

    @Test
    void circuitOpensAfterConsecutiveFailures() {
        AgentGuard guard = AgentGuard.forTest(2, 30);
        AtomicInteger calls = new AtomicInteger();
        for (int i = 0; i < 2; i++) {
            assertThrows(IllegalStateException.class, () -> guard.write(() -> {
                calls.incrementAndGet();
                throw new IllegalStateException("agent down");
            }));
        }
        assertEquals("OPEN", guard.writeState());
        IllegalStateException open = assertThrows(IllegalStateException.class, () -> guard.write(() -> {
            calls.incrementAndGet();
            return "should-not-run";
        }));
        assertTrue(open.getMessage().contains("熔断"));
        assertEquals(2, calls.get());
    }

    @Test
    void onlyConnectionFailureIsSafeToFallback() {
        assertTrue(AgentClient.connectionFailed(new ConnectException("Connection refused")));
        assertFalse(AgentClient.connectionFailed(new IllegalStateException("Read timed out")));
    }
}
