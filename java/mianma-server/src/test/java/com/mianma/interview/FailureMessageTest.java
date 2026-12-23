package com.mianma.interview;

import com.mianma.interview.service.InterviewService;
import org.junit.jupiter.api.Test;

import java.util.Map;

import static org.junit.jupiter.api.Assertions.*;

/** 面试失败时，页面按原因显示固定的中文提示，不转述原始错误。 */
class FailureMessageTest {

    @Test
    void mapsKnownReasons() {
        assertTrue(InterviewService.failureMessage(Map.of("kind", "BALANCE")).contains("余额不足"));
        assertTrue(InterviewService.failureMessage(Map.of("kind", "TIMEOUT")).contains("超时"));
        assertTrue(InterviewService.failureMessage(Map.of("kind", "RATE_LIMIT")).contains("限流"));
        assertTrue(InterviewService.failureMessage(Map.of("kind", "BAD_OUTPUT")).contains("不合格"));
        assertTrue(InterviewService.failureMessage(Map.of("kind", "UNAVAILABLE")).contains("不可用"));
    }

    @Test
    void unknownReasonUsesGenericMessageAndIgnoresRawText() {
        String text = InterviewService.failureMessage(Map.of("kind", "sk-secret Traceback", "message", "Bearer abc"));
        assertTrue(text.contains("出现错误"));
        assertFalse(text.contains("sk-"));
        assertFalse(text.contains("Traceback"));
        assertFalse(text.contains("Bearer"));
        assertTrue(InterviewService.failureMessage(null).contains("出现错误"));
    }
}
