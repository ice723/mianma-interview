package com.mianma.server;

public final class TraceContext {
    public static final String HEADER = "X-Trace-Id";
    private static final ThreadLocal<String> HOLDER = new ThreadLocal<>();

    private TraceContext() {}

    public static void set(String traceId) { HOLDER.set(traceId); }
    public static String get() { return HOLDER.get(); }

    public static String getOrCreate() {
        String current = HOLDER.get();
        if (current == null || current.isBlank()) {
            current = java.util.UUID.randomUUID().toString().replace("-", "");
            HOLDER.set(current);
        }
        return current;
    }

    public static void clear() { HOLDER.remove(); }
}
