package com.mianma.interview.service;

import com.baomidou.mybatisplus.core.conditions.query.LambdaQueryWrapper;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.mianma.common.security.LoginUser;
import com.mianma.interview.client.AgentClient;
import com.mianma.interview.entity.*;
import com.mianma.interview.entity.ResumeLibrary;
import com.mianma.interview.mapper.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Lazy;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.LocalDateTime;
import java.util.*;

@Service
public class TargetService {
    private final JobTargetMapper targetMapper;
    private final ResumeMapper resumeMapper;
    private final RepoSourceMapper repoMapper;
    private final CodeFileMapper fileMapper;
    private final CodeSymbolMapper symbolMapper;
    private final JdRequirementMapper requirementMapper;
    private final GapItemMapper gapMapper;
    private final AccessService accessService;
    private final AgentClient agentClient;
    private final PdfTextExtractor pdfTextExtractor;
    private final ResumeTextExtractor resumeTextExtractor;
    private final ResumeService resumeService;
    private final RepoParseJob parseJob;
    private final Path dataDir;
    private final ObjectMapper objectMapper = new ObjectMapper();

    public TargetService(JobTargetMapper targetMapper, ResumeMapper resumeMapper, RepoSourceMapper repoMapper,
                         CodeFileMapper fileMapper, CodeSymbolMapper symbolMapper, JdRequirementMapper requirementMapper,
                         GapItemMapper gapMapper, AccessService accessService, AgentClient agentClient,
                         PdfTextExtractor pdfTextExtractor, ResumeTextExtractor resumeTextExtractor,
                         ResumeService resumeService, @Lazy RepoParseJob parseJob,
                         @Value("${mianma.data-dir}") String dataDir) {
        this.targetMapper = targetMapper;
        this.resumeMapper = resumeMapper;
        this.repoMapper = repoMapper;
        this.fileMapper = fileMapper;
        this.symbolMapper = symbolMapper;
        this.requirementMapper = requirementMapper;
        this.gapMapper = gapMapper;
        this.accessService = accessService;
        this.agentClient = agentClient;
        this.pdfTextExtractor = pdfTextExtractor;
        this.resumeTextExtractor = resumeTextExtractor;
        this.resumeService = resumeService;
        this.parseJob = parseJob;
        this.dataDir = Path.of(dataDir);
    }

    public List<JobTarget> list(Long userId) {
        return targetMapper.selectList(new LambdaQueryWrapper<JobTarget>()
                .eq(JobTarget::getUserId, userId)
                .orderByDesc(JobTarget::getId));
    }

    public Map<String, Object> detail(Long userId, Long targetId) {
        JobTarget target = accessService.requireTarget(userId, targetId);
        Resume resume = resumeMapper.selectOne(new LambdaQueryWrapper<Resume>().eq(Resume::getJobTargetId, targetId));
        RepoSource repo = repoMapper.selectOne(new LambdaQueryWrapper<RepoSource>().eq(RepoSource::getJobTargetId, targetId));
        List<GapItem> gaps = gapMapper.selectList(new LambdaQueryWrapper<GapItem>().eq(GapItem::getJobTargetId, targetId));
        Map<String, Object> map = new LinkedHashMap<>();
        map.put("target", target);
        map.put("resume", resume);
        map.put("repo", repo);
        map.put("gaps", gaps);
        map.put("resumeAnalysis", resume == null ? null : readJson(resume.getAnalysisJson()));
        return map;
    }

    public JobTarget create(LoginUser user, String title, String jdText, String resumeText,
                            MultipartFile resumeFile, String repoUrl, MultipartFile repoZip) {
        return create(user, title, jdText, resumeText, resumeFile, repoUrl, repoZip, null);
    }

    public JobTarget create(LoginUser user, String title, String jdText, String resumeText,
                            MultipartFile resumeFile, String repoUrl, MultipartFile repoZip, Long resumeId) {
        if (title == null || title.isBlank()) {
            throw new IllegalArgumentException("请填写岗位名称");
        }
        if (jdText == null || jdText.isBlank()) {
            throw new IllegalArgumentException("请粘贴岗位要求");
        }
        String resume = resumeText == null ? "" : resumeText.trim();
        String resumeName = null;
        if (resume.isBlank() && resumeId != null) {
            ResumeLibrary saved = resumeService.require(user.getId(), resumeId);
            resume = saved.getContentText();
            resumeName = saved.getFileName();
        }
        if (resume.isBlank() && resumeFile != null && !resumeFile.isEmpty()) {
            resume = resumeTextExtractor.extract(resumeFile);
            resumeName = resumeFile.getOriginalFilename();
        }
        if (resume.isBlank()) {
            throw new IllegalArgumentException("请粘贴简历、选择已保存简历，或上传 PDF / DOCX");
        }
        boolean hasUrl = repoUrl != null && !repoUrl.isBlank();
        boolean hasZip = repoZip != null && !repoZip.isEmpty();
        if (hasUrl) {
            RepoUrlGuard.check(repoUrl);
        }

        JobTarget target = new JobTarget();
        target.setUserId(user.getId());
        target.setTitle(title.trim());
        target.setJdText(jdText);
        target.setStatus("PARSING");
        target.setCreatedAt(LocalDateTime.now());
        target.setUpdatedAt(LocalDateTime.now());
        targetMapper.insert(target);

        Resume resumeRow = new Resume();
        resumeRow.setUserId(user.getId());
        resumeRow.setJobTargetId(target.getId());
        resumeRow.setContentText(resume);
        resumeRow.setFileName(resumeName);
        resumeRow.setCreatedAt(LocalDateTime.now());
        resumeMapper.insert(resumeRow);

        if (hasUrl || hasZip) {
            RepoSource repo = new RepoSource();
            repo.setUserId(user.getId());
            repo.setJobTargetId(target.getId());
            repo.setRepoUrl(hasUrl ? repoUrl.trim() : null);
            repo.setStatus("PENDING");
            repo.setFileCount(0);
            repo.setCreatedAt(LocalDateTime.now());
            if (hasZip) {
                repo.setZipPath(saveZip(user.getId(), target.getId(), repoZip).toString());
            }
            repoMapper.insert(repo);
        }
        parseJob.run(target.getId());
        return target;
    }

    public void parseNow(Long targetId) {
        JobTarget target = targetMapper.selectById(targetId);
        RepoSource repo = repoMapper.selectOne(new LambdaQueryWrapper<RepoSource>().eq(RepoSource::getJobTargetId, targetId));
        Resume resume = resumeMapper.selectOne(new LambdaQueryWrapper<Resume>().eq(Resume::getJobTargetId, targetId));
        try {
            Map<String, Object> parsed = Map.of();
            Map<String, Object> analyzeReq = new LinkedHashMap<>();
            analyzeReq.put("jdText", target.getJdText());
            analyzeReq.put("resumeText", resume.getContentText());
            if (repo != null) {
                repo.setStatus("PARSING");
                repoMapper.updateById(repo);
                Map<String, Object> payload = new LinkedHashMap<>();
                payload.put("repoId", repo.getId());
                payload.put("repoUrl", repo.getRepoUrl());
                payload.put("zipPath", repo.getZipPath());
                parsed = agentClient.parseRepo(payload);
                saveIndex(repo, parsed);
                analyzeReq.put("repoRoot", repo.getLocalRoot());
                analyzeReq.put("files", parsed.get("files"));
                analyzeReq.put("symbols", parsed.get("symbols"));
            }
            Map<String, Object> analyzed = agentClient.analyze(analyzeReq);
            saveGaps(target.getId(), analyzed);
            saveResumeAnalysis(resume, analyzed);
            target.setStatus("READY");
            target.setModelMode(String.valueOf(analyzed.getOrDefault("modelMode", parsed.getOrDefault("modelMode", "mock"))));
            target.setErrorMessage(repo == null ? null : parseWarning(parsed));
            targetMapper.updateById(target);
        } catch (Exception ex) {
            target.setStatus("FAILED");
            target.setErrorMessage(ex.getMessage());
            targetMapper.updateById(target);
            if (repo != null) {
                repo.setStatus("FAILED");
                repo.setErrorMessage(ex.getMessage());
                repoMapper.updateById(repo);
            }
        }
    }

    private void saveResumeAnalysis(Resume resume, Map<String, Object> analyzed) {
        Object profile = analyzed.get("resumeProfile");
        if (profile == null) {
            return;
        }
        try {
            resume.setAnalysisJson(objectMapper.writeValueAsString(profile));
            resumeMapper.updateById(resume);
        } catch (Exception ignored) {
        }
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

    @SuppressWarnings("unchecked")
    private void saveIndex(RepoSource repo, Map<String, Object> parsed) {
        repo.setCommitSha(parsed.get("commitSha") == null ? null : String.valueOf(parsed.get("commitSha")));
        repo.setBranchName(parsed.get("branch") == null ? null : String.valueOf(parsed.get("branch")));
        repo.setLocalRoot(String.valueOf(parsed.get("root")));
        repo.setFileCount(parsed.get("fileCount") == null ? 0 : Integer.parseInt(String.valueOf(parsed.get("fileCount"))));
        repo.setStatus("READY");
        repo.setErrorMessage(parseWarning(parsed));
        repoMapper.updateById(repo);
        fileMapper.delete(new LambdaQueryWrapper<CodeFile>().eq(CodeFile::getRepoId, repo.getId()));
        symbolMapper.delete(new LambdaQueryWrapper<CodeSymbol>().eq(CodeSymbol::getRepoId, repo.getId()));
        List<Map<String, Object>> files = (List<Map<String, Object>>) parsed.getOrDefault("files", List.of());
        for (Map<String, Object> item : files) {
            CodeFile file = new CodeFile();
            file.setRepoId(repo.getId());
            file.setFilePath(String.valueOf(item.get("file_path")));
            file.setLanguage(String.valueOf(item.get("language")));
            file.setLineCount(Integer.parseInt(String.valueOf(item.get("line_count"))));
            fileMapper.insert(file);
        }
        List<Map<String, Object>> symbols = (List<Map<String, Object>>) parsed.getOrDefault("symbols", List.of());
        for (Map<String, Object> item : symbols) {
            CodeSymbol symbol = new CodeSymbol();
            symbol.setRepoId(repo.getId());
            symbol.setFilePath(String.valueOf(item.get("file_path")));
            symbol.setSymbolKind(String.valueOf(item.get("symbol_kind")));
            symbol.setSymbolName(String.valueOf(item.get("symbol_name")));
            symbol.setStartLine(Integer.parseInt(String.valueOf(item.get("start_line"))));
            symbol.setEndLine(Integer.parseInt(String.valueOf(item.get("end_line"))));
            Object annot = item.get("annotations");
            symbol.setAnnotations(annot == null ? "" : String.valueOf(annot));
            symbol.setLanguage(String.valueOf(item.get("language")));
            symbolMapper.insert(symbol);
        }
    }

    @SuppressWarnings("unchecked")
    private void saveGaps(Long targetId, Map<String, Object> analyzed) throws Exception {
        requirementMapper.delete(new LambdaQueryWrapper<JdRequirement>().eq(JdRequirement::getJobTargetId, targetId));
        gapMapper.delete(new LambdaQueryWrapper<GapItem>().eq(GapItem::getJobTargetId, targetId));
        List<Map<String, Object>> requirements = (List<Map<String, Object>>) analyzed.getOrDefault("requirements", List.of());
        Map<String, Long> reqIds = new HashMap<>();
        for (Map<String, Object> item : requirements) {
            JdRequirement row = new JdRequirement();
            row.setJobTargetId(targetId);
            row.setText(String.valueOf(item.get("text")));
            row.setCategory(String.valueOf(item.getOrDefault("category", "技能")));
            requirementMapper.insert(row);
            reqIds.put(row.getText(), row.getId());
        }
        List<Map<String, Object>> gaps = (List<Map<String, Object>>) analyzed.getOrDefault("gaps", List.of());
        for (Map<String, Object> item : gaps) {
            GapItem gap = new GapItem();
            gap.setJobTargetId(targetId);
            String text = String.valueOf(item.get("requirement"));
            gap.setRequirementText(text);
            gap.setRequirementId(reqIds.get(text));
            gap.setResumeEvidence(String.valueOf(item.getOrDefault("resume_evidence", "")));
            Map<String, Object> evidence = new LinkedHashMap<>();
            evidence.put("items", item.getOrDefault("code_evidence", List.of()));
            evidence.put("compare", item.getOrDefault("compare_evidence", List.of()));
            gap.setCodeEvidence(objectMapper.writeValueAsString(evidence));
            gap.setStatus(String.valueOf(item.get("status")));
            gap.setNote(String.valueOf(item.getOrDefault("note", "")));
            gapMapper.insert(gap);
        }
    }

    @SuppressWarnings("unchecked")
    private String parseWarning(Map<String, Object> parsed) {
        Object raw = parsed.get("parseErrors");
        if (!(raw instanceof List<?> list) || list.isEmpty()) {
            return null;
        }
        List<String> parts = new ArrayList<>();
        for (Object item : list) {
            if (item instanceof Map<?, ?> map) {
                parts.add(String.valueOf(map.get("file")) + "：" + String.valueOf(map.get("reason")));
            } else {
                parts.add(String.valueOf(item));
            }
        }
        String text = "有文件解析失败，已记录，没有静默丢弃。" + String.join("；", parts);
        return text.length() > 500 ? text.substring(0, 500) : text;
    }

    private Path saveZip(Long userId, Long targetId, MultipartFile zip) {
        try {
            String name = zip.getOriginalFilename() == null ? "" : zip.getOriginalFilename().toLowerCase(Locale.ROOT);
            if (!name.endsWith(".zip")) {
                throw new IllegalArgumentException("仓库压缩包必须是 zip");
            }
            Path dir = dataDir.resolve("uploads").resolve(String.valueOf(userId));
            Files.createDirectories(dir);
            Path dest = dir.resolve("target-" + targetId + ".zip");
            zip.transferTo(dest);
            return dest.toAbsolutePath();
        } catch (IllegalArgumentException ex) {
            throw ex;
        } catch (Exception ex) {
            throw new IllegalArgumentException("保存 zip 失败：" + ex.getMessage());
        }
    }
}
