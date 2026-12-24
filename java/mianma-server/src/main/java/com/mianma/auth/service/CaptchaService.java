package com.mianma.auth.service;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import javax.imageio.ImageIO;
import java.awt.Color;
import java.awt.Font;
import java.awt.Graphics2D;
import java.awt.RenderingHints;
import java.awt.image.BufferedImage;
import java.io.ByteArrayOutputStream;
import java.security.SecureRandom;
import java.time.Clock;
import java.time.Instant;
import java.util.Base64;
import java.util.Iterator;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 登录验证码由后端生成并保存在进程内。
 * 校验时立刻作废，过期后也不能再用。V1 不引入 Redis。
 */
@Service
public class CaptchaService {
    static final String ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ";
    static final int CODE_LENGTH = 4;
    private static final int WIDTH = 132;
    private static final int HEIGHT = 44;

    private final ConcurrentHashMap<String, Entry> store = new ConcurrentHashMap<>();
    private final SecureRandom random = new SecureRandom();
    private final long ttlSeconds;
    private final Clock clock;

    @Autowired
    public CaptchaService(@Value("${mianma.captcha-ttl-seconds:120}") long ttlSeconds) {
        this(ttlSeconds, Clock.systemUTC());
    }

    public CaptchaService(long ttlSeconds, Clock clock) {
        this.ttlSeconds = Math.max(1, ttlSeconds);
        this.clock = clock;
    }

    public Issued issue() {
        purgeExpired();
        String code = randomCode();
        String captchaId = UUID.randomUUID().toString().replace("-", "");
        Instant expiresAt = clock.instant().plusSeconds(ttlSeconds);
        store.put(captchaId, new Entry(code, expiresAt));
        return new Issued(captchaId, renderPngBase64(code), code);
    }

    /**
     * 取出并作废该验证码。错误、过期、缺失或已经用过都返回 false。
     */
    public boolean consume(String captchaId, String answer) {
        if (captchaId == null || captchaId.isBlank()) {
            return false;
        }
        Entry entry = store.remove(captchaId.trim());
        if (entry == null || !clock.instant().isBefore(entry.expiresAt)) {
            return false;
        }
        if (answer == null) {
            return false;
        }
        return entry.code.equalsIgnoreCase(answer.trim());
    }

    private void purgeExpired() {
        Instant now = clock.instant();
        Iterator<Map.Entry<String, Entry>> it = store.entrySet().iterator();
        while (it.hasNext()) {
            if (!now.isBefore(it.next().getValue().expiresAt)) {
                it.remove();
            }
        }
    }

    private String randomCode() {
        StringBuilder sb = new StringBuilder(CODE_LENGTH);
        for (int i = 0; i < CODE_LENGTH; i++) {
            sb.append(ALPHABET.charAt(random.nextInt(ALPHABET.length())));
        }
        return sb.toString();
    }

    private String renderPngBase64(String code) {
        BufferedImage image = new BufferedImage(WIDTH, HEIGHT, BufferedImage.TYPE_INT_RGB);
        Graphics2D g = image.createGraphics();
        try {
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON);
            g.setColor(new Color(247, 243, 234));
            g.fillRect(0, 0, WIDTH, HEIGHT);
            for (int i = 0; i < 6; i++) {
                g.setColor(new Color(160 + random.nextInt(60), 150 + random.nextInt(50), 130 + random.nextInt(50)));
                g.drawLine(random.nextInt(WIDTH), random.nextInt(HEIGHT), random.nextInt(WIDTH), random.nextInt(HEIGHT));
            }
            g.setFont(new Font(Font.SANS_SERIF, Font.BOLD, 26));
            for (int i = 0; i < code.length(); i++) {
                g.setColor(new Color(20 + random.nextInt(50), 40 + random.nextInt(50), 30 + random.nextInt(40)));
                int x = 14 + i * 28;
                int y = 30 + random.nextInt(6);
                double angle = (random.nextDouble() - 0.5) * 0.4;
                g.rotate(angle, x, y);
                g.drawString(String.valueOf(code.charAt(i)), x, y);
                g.rotate(-angle, x, y);
            }
            for (int i = 0; i < 30; i++) {
                g.setColor(new Color(90 + random.nextInt(80), 90 + random.nextInt(80), 80 + random.nextInt(80)));
                g.fillRect(random.nextInt(WIDTH), random.nextInt(HEIGHT), 1, 1);
            }
        } finally {
            g.dispose();
        }
        try (ByteArrayOutputStream out = new ByteArrayOutputStream()) {
            ImageIO.write(image, "png", out);
            return Base64.getEncoder().encodeToString(out.toByteArray());
        } catch (Exception ex) {
            throw new IllegalStateException("验证码图片生成失败");
        }
    }

    public record Issued(String captchaId, String imageBase64, String code) {
    }

    private record Entry(String code, Instant expiresAt) {
    }
}
