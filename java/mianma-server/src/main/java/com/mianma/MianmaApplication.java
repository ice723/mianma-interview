package com.mianma;

import org.mybatis.spring.annotation.MapperScan;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.cloud.openfeign.EnableFeignClients;
import org.springframework.scheduling.annotation.EnableAsync;

/**
 * 面码 Java 单体入口。
 * 登录、岗位、简历、面试状态都在这一个进程里。
 * Python 服务负责拉仓库、建索引、出题和评分。
 */
@SpringBootApplication
@MapperScan({"com.mianma.auth.mapper", "com.mianma.interview.mapper"})
@EnableFeignClients(basePackages = "com.mianma.interview.client")
@EnableAsync
public class MianmaApplication {
    public static void main(String[] args) {
        SpringApplication.run(MianmaApplication.class, args);
    }
}
