package com.mianma.server;

import org.junit.jupiter.api.Test;
import org.springframework.boot.DefaultApplicationArguments;

import static org.junit.jupiter.api.Assertions.assertDoesNotThrow;
import static org.junit.jupiter.api.Assertions.assertThrows;

class SecretGuardTest {
    private static final String PLACEHOLDER_JWT = "change-me-jwt-secret-at-least-32-bytes!!";
    private static final String PLACEHOLDER_TOKEN = "change-me-internal-token";

    @Test
    void placeholderOnLoopbackOnlyWarns() {
        SecretGuard guard = new SecretGuard("127.0.0.1", PLACEHOLDER_JWT, PLACEHOLDER_TOKEN);
        assertDoesNotThrow(() -> guard.run(new DefaultApplicationArguments()));
    }

    @Test
    void placeholderOnPublicAddressRefusesToStart() {
        SecretGuard guard = new SecretGuard("0.0.0.0", PLACEHOLDER_JWT, "random-internal-token");
        assertThrows(IllegalStateException.class, () -> guard.run(new DefaultApplicationArguments()));
        SecretGuard guard2 = new SecretGuard("0.0.0.0", "random-jwt-secret-random-jwt-secret", PLACEHOLDER_TOKEN);
        assertThrows(IllegalStateException.class, () -> guard2.run(new DefaultApplicationArguments()));
    }

    @Test
    void randomSecretsOnPublicAddressAreAllowed() {
        SecretGuard guard = new SecretGuard("0.0.0.0", "random-jwt-secret-random-jwt-secret", "random-internal-token");
        assertDoesNotThrow(() -> guard.run(new DefaultApplicationArguments()));
    }
}
