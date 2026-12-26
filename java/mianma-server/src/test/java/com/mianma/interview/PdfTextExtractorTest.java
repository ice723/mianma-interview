package com.mianma.interview;

import com.mianma.interview.service.PdfTextExtractor;
import org.apache.pdfbox.pdmodel.PDDocument;
import org.apache.pdfbox.pdmodel.PDPage;
import org.apache.pdfbox.pdmodel.PDPageContentStream;
import org.apache.pdfbox.pdmodel.font.PDType1Font;
import org.apache.pdfbox.pdmodel.font.Standard14Fonts;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;

import java.io.ByteArrayOutputStream;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class PdfTextExtractorTest {
    private byte[] pdfWithText(String text) throws Exception {
        try (PDDocument doc = new PDDocument()) {
            PDPage page = new PDPage();
            doc.addPage(page);
            try (PDPageContentStream cs = new PDPageContentStream(doc, page)) {
                cs.beginText();
                cs.setFont(new PDType1Font(Standard14Fonts.FontName.HELVETICA), 12);
                cs.newLineAtOffset(50, 700);
                cs.showText(text);
                cs.endText();
            }
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            doc.save(out);
            return out.toByteArray();
        }
    }

    @Test
    void extractsTextAndCollapsesLayoutSpaces() throws Exception {
        byte[] pdf = pdfWithText("Hello Resume 123");
        String text = new PdfTextExtractor().extract(
                new MockMultipartFile("file", "resume.pdf", "application/pdf", pdf));
        assertTrue(text.contains("Hello Resume 123"));
    }

    @Test
    void blankPdfIsRejected() throws Exception {
        byte[] pdf = pdfWithText(" ");
        IllegalArgumentException ex = assertThrows(IllegalArgumentException.class, () ->
                new PdfTextExtractor().extract(
                        new MockMultipartFile("file", "blank.pdf", "application/pdf", pdf)));
        assertEquals("PDF 里没有可读文字，请改贴文本简历", ex.getMessage());
    }
}