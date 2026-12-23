package com.mianma.interview.service;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.stream.Stream;

/**
 * 仓库内容指纹：把解压后的文件按相对路径排序，逐个计算 SHA-256 再汇总。
 * 同一个 zip 重复上传会得到不同的 repo_id，但指纹相同，薄弱点因此可以按“同一个仓库”合并。
 */
public final class RepoFingerprint {
    private static final Map<String, String> CACHE = new ConcurrentHashMap<>();

    private RepoFingerprint() {
    }

    public static String of(String localRoot) {
        if (localRoot == null || localRoot.isBlank()) {
            return "";
        }
        return CACHE.computeIfAbsent(localRoot, RepoFingerprint::compute);
    }

    private static String compute(String localRoot) {
        Path root = Path.of(localRoot);
        if (!Files.isDirectory(root)) {
            return "";
        }
        try (Stream<Path> stream = Files.walk(root)) {
            List<Path> files = new ArrayList<>(stream.filter(Files::isRegularFile).toList());
            files.sort((a, b) -> root.relativize(a).toString().compareTo(root.relativize(b).toString()));
            MessageDigest total = MessageDigest.getInstance("SHA-256");
            for (Path file : files) {
                total.update(root.relativize(file).toString().replace('\\', '/').getBytes("UTF-8"));
                total.update(MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(file)));
            }
            StringBuilder sb = new StringBuilder();
            for (byte b : total.digest()) {
                sb.append(String.format("%02x", b));
            }
            return sb.toString();
        } catch (IOException | java.security.NoSuchAlgorithmException ex) {
            return "";
        }
    }
}
