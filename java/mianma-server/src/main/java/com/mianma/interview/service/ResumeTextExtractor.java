package com.mianma.interview.service;

import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/** 从 PDF 或 DOCX 抽出纯文本。DOCX 只读 word/document.xml，不执行宏。 */
@Component
public class ResumeTextExtractor {
    private final PdfTextExtractor pdfTextExtractor;

    public ResumeTextExtractor(PdfTextExtractor pdfTextExtractor) {
        this.pdfTextExtractor = pdfTextExtractor;
    }

    public String extract(MultipartFile file) {
        String name = file.getOriginalFilename() == null ? "" : file.getOriginalFilename().toLowerCase(Locale.ROOT);
        if (name.endsWith(".pdf")) {
            return pdfTextExtractor.extract(file);
        }
        if (name.endsWith(".docx")) {
            return extractDocx(file);
        }
        throw new IllegalArgumentException("简历文件只支持 PDF 或 DOCX");
    }

    private String extractDocx(MultipartFile file) {
        try {
            byte[] bytes = file.getBytes();
            try (ZipInputStream zip = new ZipInputStream(new ByteArrayInputStream(bytes))) {
                ZipEntry entry;
                while ((entry = zip.getNextEntry()) != null) {
                    if ("word/document.xml".equals(entry.getName())) {
                        String xml = new String(zip.readAllBytes(), StandardCharsets.UTF_8);
                        String text = xml.replaceAll("</w:p>", "\n")
                                .replaceAll("<[^>]+>", "")
                                .replace("&amp;", "&")
                                .replace("&lt;", "<")
                                .replace("&gt;", ">")
                                .replace("&quot;", "\"")
                                .trim();
                        if (text.isBlank()) {
                            throw new IllegalArgumentException("DOCX 里没有可读文字，请改贴文本简历");
                        }
                        return text;
                    }
                }
            }
            throw new IllegalArgumentException("无法读取 DOCX，请改贴文本或上传 PDF");
        } catch (IllegalArgumentException ex) {
            throw ex;
        } catch (Exception ex) {
            throw new IllegalArgumentException("无法读取 DOCX：" + ex.getMessage());
        }
    }
}
