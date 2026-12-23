package com.mianma.interview;

import com.mianma.interview.entity.WeakPoint;
import com.mianma.interview.service.InterviewService;
import com.mianma.interview.service.RepoFingerprint;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.junit.jupiter.api.Assertions.*;

/**
 * 同一个仓库重复上传会得到新的 repo_id。薄弱点列表里，同一仓库下主题和文字相同的薄弱点只显示一条。
 */
@SpringBootTest
class WeakPointDedupeTest {

    @Autowired
    InterviewService interviewService;

    @Autowired
    JdbcTemplate jdbcTemplate;

    @TempDir
    Path temp;

    private Path repo(String name, String content) throws Exception {
        Path root = temp.resolve(name);
        Files.createDirectories(root.resolve("src"));
        Files.writeString(root.resolve("src/App.java"), content);
        return root;
    }

    @Test
    void sameContentHasSameFingerprint() throws Exception {
        Path a = repo("a", "class App {}");
        Path b = repo("b", "class App {}");
        Path c = repo("c", "class App { int x; }");
        assertEquals(RepoFingerprint.of(a.toString()), RepoFingerprint.of(b.toString()));
        assertNotEquals(RepoFingerprint.of(a.toString()), RepoFingerprint.of(c.toString()));
    }

    @Test
    void reuploadedRepoDoesNotDuplicateWeakPoints() throws Exception {
        Path a = repo("r1", "class Same {}");
        Path b = repo("r2", "class Same {}");
        Path other = repo("r3", "class Other {}");
        jdbcTemplate.update("INSERT INTO repo_source (id, user_id, job_target_id, local_root, status) VALUES (901, 77, 1, ?, 'READY')", a.toString());
        jdbcTemplate.update("INSERT INTO repo_source (id, user_id, job_target_id, local_root, status) VALUES (902, 77, 2, ?, 'READY')", b.toString());
        jdbcTemplate.update("INSERT INTO repo_source (id, user_id, job_target_id, local_root, status) VALUES (903, 77, 3, ?, 'READY')", other.toString());
        jdbcTemplate.update("INSERT INTO weak_point (user_id, repo_id, topic, point_text, miss_count, status) VALUES (77, 901, '了解 Redis', '说明 doFilterInternal 的职责', 1, '待复习')");
        jdbcTemplate.update("INSERT INTO weak_point (user_id, repo_id, topic, point_text, miss_count, status) VALUES (77, 902, '了解 Redis', '说明 doFilterInternal 的职责', 2, '已掌握')");
        jdbcTemplate.update("INSERT INTO weak_point (user_id, repo_id, topic, point_text, miss_count, status) VALUES (77, 903, '了解 Redis', '说明 doFilterInternal 的职责', 1, '待复习')");
        List<WeakPoint> rows = interviewService.weakPoints(77L);
        assertEquals(2, rows.size(), "同一仓库重复上传后的相同薄弱点应合并，不同仓库的保留");
        WeakPoint merged = rows.stream().filter(w -> w.getRepoId() != 903L).findFirst().orElseThrow();
        assertEquals(3, merged.getMissCount());
        assertEquals("待复习", merged.getStatus());
    }
}
