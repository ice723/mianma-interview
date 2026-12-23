package com.mianma.interview.service;

import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** 从回答里抽出类名、方法名，到索引里核对。 */
public final class IdentifierCheck {
    private static final Pattern CLASS_RE = Pattern.compile("\\b([A-Z][A-Za-z0-9]{2,})\\b");
    private static final Pattern TICK_RE = Pattern.compile("`([A-Za-z_][A-Za-z0-9_]*)`");
    private static final Pattern CALL_RE = Pattern.compile("\\b([a-z][A-Za-z0-9]{2,})\\s*\\(");
    private static final Set<String> SKIP = Set.of(
            "JSON", "HTTP", "HTTPS", "SSE", "JWT", "API", "SQL", "PDF", "Java", "Python", "Vue", "Spring", "Mock"
    );

    private IdentifierCheck() {}

    public static List<String> unknown(String answer, Set<String> symbolNames) {
        List<String> unknown = new ArrayList<>();
        for (String name : extract(answer)) {
            if (!symbolNames.contains(name)) {
                unknown.add(name);
            }
        }
        return unknown;
    }

    public static List<String> extract(String answer) {
        LinkedHashSet<String> found = new LinkedHashSet<>();
        collect(TICK_RE, answer, found);
        collect(CLASS_RE, answer, found);
        collect(CALL_RE, answer, found);
        return new ArrayList<>(found);
    }

    private static void collect(Pattern pattern, String answer, Set<String> found) {
        Matcher matcher = pattern.matcher(answer == null ? "" : answer);
        while (matcher.find()) {
            String name = matcher.group(1);
            if (!SKIP.contains(name)) {
                found.add(name);
            }
        }
    }
}
