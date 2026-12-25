package com.mianma.interview.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mianma.common.security.LoginUser;
import com.mianma.interview.client.AgentClient;
import com.mianma.interview.entity.ResumeLibrary;
import com.mianma.interview.mapper.ResumeLibraryMapper;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.time.LocalDateTime;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@Service
public class ResumeService {
    private final ResumeLibraryMapper mapper;
    private final ResumeTextExtractor extractor;
    private final AgentClient agentClient;
    private final ObjectMapper objectMapper = new ObjectMapper();

    public ResumeService(ResumeLibraryMapper mapper, ResumeTextExtractor extractor, AgentClient agentClient) {
        this.mapper = mapper;
        this.extractor = extractor;
        this.agentClient = agentClient;
    }

    public List<ResumeLibrary> list(Long userId) {
        return mapper.selectList(new LambdaQueryWrapper<ResumeLibrary>()
                .eq(ResumeLibrary::getUserId, userId)
                .orderByDesc(ResumeLibrary::getId));
    }

    public ResumeLibrary require(Long userId, Long id) {
        ResumeLibrary row = mapper.selectById(id);
        if (row == null || !userId.equals(row.getUserId())) {
            throw new IllegalArgumentException("简历不存在");
        }
        return row;
    }

    public Map<String, Object> detail(Long userId, Long id) {
        ResumeLibrary row = require(userId, id);
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("resume", row);
        map.put("analysis", readJson(row.getAnalysisJson()));
        return map;
    }

    public ResumeLibrary save(LoginUser user, String title, String resumeText, MultipartFile file, String jdText) {
        String text = resumeText == null ? "" : resumeText.trim();
        String fileName = null;
        if (text.isBlank() && file != null && !file.isEmpty()) {
            text = extractor.extract(file);
            fileName = file.getOriginalFilename();
        }
        if (text.isBlank()) {
            throw new IllegalArgumentException("请粘贴简历或上传 PDF / DOCX");
        }
        ResumeLibrary row = new ResumeLibrary();
        row.setUserId(user.getId());
        row.setTitle(title == null || title.isBlank() ? "未命名简历" : title.trim());
        row.setContentText(text);
        row.setFileName(fileName);
        row.setCreatedAt(LocalDateTime.now());
        row.setUpdatedAt(LocalDateTime.now());
        mapper.insert(row);
        analyzeAndSave(row, jdText);
        return mapper.selectById(row.getId());
    }

    public Map<String, Object> reanalyze(Long userId, Long id, String jdText) {
        ResumeLibrary row = require(userId, id);
        analyzeAndSave(row, jdText);
        return detail(userId, id);
    }

    private void analyzeAndSave(ResumeLibrary row, String jdText) {
        Map<String, Object> payload = new LinkedHashMap<>();
        payload.put("resumeText", row.getContentText());
        payload.put("jdText", jdText == null ? "" : jdText);
        Map<String, Object> analyzed = agentClient.analyzeResume(payload);
        try {
            row.setAnalysisJson(objectMapper.writeValueAsString(analyzed));
        } catch (Exception ex) {
            throw new IllegalStateException("保存简历分析失败");
        }
        row.setUpdatedAt(LocalDateTime.now());
        mapper.updateById(row);
    }

    private Object readJson(String text) {
        if (text == null || text.isBlank()) {
            return null;
        }
        try {
            return objectMapper.readValue(text, new TypeReference<Object>() {});
        } catch (Exception ex) {
            return text;
        }
    }
}
