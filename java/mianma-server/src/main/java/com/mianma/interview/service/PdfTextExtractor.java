package com.mianma.interview.service;

import org.apache.pdfbox.Loader;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.text.PDFTextStripper;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

@Component
public class PdfTextExtractor {
    public String extract(MultipartFile file) {
        try (PDDocument document = Loader.loadPDF(file.getBytes())) {
            PDFTextStripper stripper = new PDFTextStripper();
            // 按位置排序，避免多栏排版把文字顺序打乱
            stripper.setSortByPosition(true);
            String text = normalize(stripper.getText(document));
            if (text.isBlank()) {
                throw new IllegalArgumentException("PDF 里没有可读文字，请改贴文本简历");
            }
            if (looksGarbled(text)) {
                throw new IllegalArgumentException("这份 PDF 的文字编码无法识别，请改贴文本简历或上传 DOCX");
            }
            return text;
        } catch (IllegalArgumentException ex) {
            throw ex;
        } catch (Exception ex) {
            throw new IllegalArgumentException("无法读取 PDF：" + ex.getMessage());
        }
    }

    /** 去掉排版产生的长串空格和控制字符，保留换行。 */
    private String normalize(String text) {
        if (text == null) {
            return "";
        }
        String cleaned = text.replaceAll("[\\x00-\\x08\\x0B\\x0C\\x0E-\\x1F]", "");
        cleaned = cleaned.replaceAll("[ \\t\\u00A0]{2,}", " ");
        StringBuilder sb = new StringBuilder();
        for (String line : cleaned.split("\n", -1)) {
            sb.append(line.stripTrailing()).append('\n');
        }
        return sb.toString().replaceAll("\n{3,}", "\n\n").trim();
    }

    /** 字体缺少编码映射时 PDFBox 会输出 (cid:xx) 或大量替换符，这种文本不能拿去分析。 */
    private boolean looksGarbled(String text) {
        if (text.contains("(cid:")) {
            return true;
        }
        long bad = text.chars().filter(c -> c == 0xFFFD).count();
        return bad > 0 && bad * 20 > text.length();
    }
}