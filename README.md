# 面码 · 对照代码的模拟面试

面向实习求职的模拟面试系统。用户贴出岗位要求、简历和自己的公开仓库后，系统先做三方对照，再围绕真实代码提问、追问和复盘。

仓库名：`mianma-interview`。

## 需求背景

下面是设想场景，不是调研结论。

准备实习面试时，很多人会背面试题，也会请 AI 改简历。技术面却经常打开简历上的项目往细里问：这个接口从进来到返回经过了哪几个类？这里为什么这样写？如果项目是跟着教程或借助 AI 完成的，就容易讲不清具体代码。同一个项目投不同岗位，面试官关心的点也不一样。现有练习方式大多只看简历文字，回答好不好也缺少能对照代码复核的依据。所以做了这个工具：先对照 JD、简历和项目代码找出差距，再针对真实代码提问，评分时列出漏掉的要点、与代码不符的说法，以及回答里查不到的类名和方法名。

## 能做什么（V1）

1. 登录后粘贴 JD，粘贴简历或上传 PDF，填写 GitHub / Gitee 公开仓库，或上传 zip。
2. 只读拉取仓库并记录 commit，建立类、方法、注解、文件和行号索引。Java 用 tree-sitter 语法解析，Python 用标准库 `ast`。解析失败的文件会记录并在对照页提示。不会执行仓库里的代码。
3. 三方对照：每条 JD 要求，简历有没有体现，代码里有没有实现。简历写了但代码找不到，会单独标出。
4. 文字模拟面试：按对照结果选 4 到 6 个主题。题目引用的代码位置由程序校验，不通过就带着合法范围重试。索引里找不到的主题会直接说明没找到，请用户讲这项经历做在哪里、做到什么程度，不会拿无关代码充数。得分点预先保存，面试过程中不给前端。每题最多追问 2 次。
5. 复盘时列出覆盖点、遗漏点、与代码矛盾的说法，以及回答里查不到的标识符。只复述题目或只点名类名、文件行号，不能算覆盖得分点。等级和总分由代码计算。总分是各轮得分的加权平均：普通题权重 1，追问权重 0.5。
6. 薄弱点留给下一场优先练习。
7. 刷新、退出或服务重启后可以接着面。同一轮回答只处理一次，乱序提交会被拒绝。

不做：语音、自动投递、私有仓库授权、视频、手撕代码、向量检索。

## 流程

```mermaid
flowchart TD
  A[登录] --> B[贴 JD / 简历 / 仓库]
  B --> C[Java 保存并后台解析]
  C --> D[Python 下载 zip 并建结构索引]
  D --> E[拆 JD、对照简历和代码]
  E --> F[展示差距]
  F --> G[出题并校验引用]
  G --> H[暂停等待回答]
  H --> I[评分并核对标识符]
  I --> J{需要追问且未满 2 次?}
  J -->|是| G
  J -->|否且还有主题| G
  J -->|否且主题问完| K[复盘报告和薄弱点]
```

## 架构

```mermaid
flowchart LR
  Browser[Vue 3 前端 :8090] --> Java[Spring Boot 单体 :8081]
  Java --> MySQL[(MySQL)]
  Java -->|OpenFeign + 内部令牌 + Trace Id| Agent[FastAPI / LangGraph :8000]
  Agent --> SQLite[(checkpoint / 事件)]
  Agent --> Repo[只读仓库目录]
```

Java 负责登录、岗位、简历、索引存储、面试状态、轮次幂等和用户隔离。Python 负责拉仓库、解析、对照、出题、追问和评分。两边用 OpenFeign 调用，带超时；Feign 失败时退回同一地址的 HTTP 调用。V1 不用 RabbitMQ 和 Nacos，仓库解析用任务状态加后台线程。

## 技术选型

- Spring Boot 单体：学生项目里登录、权限和业务状态放在一个进程，方便讲清楚。
- OpenFeign：Java 调 Python 时保留超时、内部令牌和 trace id，体现一点服务间调用，但不引入注册中心。
- FastAPI + LangGraph：面试是“出题、等待、评分、再出题”的循环，适合用 checkpoint 和 interrupt 暂停。
- 结构化索引而不是向量检索：这个项目要考的是能不能讲清自己的代码，定位靠类名、方法名和行号。
- MySQL：业务数据按用户隔离存放。
- Vue 3：页面少，够用即可。

## Windows 启动

目标环境按 Windows 11、Docker Desktop 来写。端口避开 8088。

1. 安装 Docker Desktop，并确认使用 Linux 容器。
2. 复制 `.env.example` 为 `.env`。没有模型 Key 时保持 `LLM_API_KEY` 为空即可。
3. 在仓库根目录打开 PowerShell：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

4. 浏览器打开 http://127.0.0.1:8090  
   演示账号：`student` / `Student@123`

内存紧张时，compose 已给 MySQL、Java、Python 和前端设了上限。本机若不用 Docker，需要自己安装 JDK 17、Maven、Python 3.12、Node 22 和 MySQL，再分别启动三个进程。

## 配置真实模型

在 `.env` 中填写：

```
LLM_MODE=openai
LLM_API_BASE=https://你的兼容接口/v1
LLM_API_KEY=你的密钥
LLM_MODEL=模型名
```

使用 DeepSeek 时（地址不带 `/v1` 也可以，程序会在后面拼 `/chat/completions`）：

```
LLM_MODE=openai
LLM_API_BASE=https://api.deepseek.com
LLM_API_KEY=
LLM_MODEL=deepseek-flash
LLM_ENABLE_THINKING=0
LLM_MAX_TOKENS=2048
LLM_TIMEOUT_SECONDS=90
```

DeepSeek 默认开启思考模式。地址是 `api.deepseek.com` 时，程序按官方文档发送 `thinking: {"type": "disabled"}` 关闭思考；其他兼容接口在关闭思考时仍发送硅基流动的 `enable_thinking: false`。`LLM_MAX_TOKENS` 默认 2048，输出被截断时按失败处理。Key 无效、余额不足或无权限（401/402/403）时不重试。

`LLM_MODE=auto` 且 Key 为空时，自动进入 mock 模式。mock 能走通全流程，但界面和报告会标明这是 mock 结果。没有真实模型时，不要把 mock 分数写成效果数据。

## 测试

Java：

```
cd java
mvn test
```

Python：

```
cd agent
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pytest
```

前端：

```
cd frontend
npm install
npm run build
```

当前仓库里的自动化测试覆盖：多次暂停后重建图再恢复、重复与乱序提交、引用校验失败后的重试、结构化输出缺字段后的重试、标识符核对、zip 路径穿越和 zip 炸弹、用户隔离、登录和模型相关接口限流、调用 Python 的熔断、重启后中断任务的失败标记、抄题和空泛回答不能判为掌握、索引缺失主题不能引用无关代码、Java 语法解析和解析失败记录、对照证据去重，以及总分加权规则。真实模型效果、Windows 实机启动，需要在对应环境里另测。

更完整的设计说明见 `docs/设计说明.md`。面试时按代码讲考点，见 `docs/knowledge-map.md`。仓库简介见 `docs/repo-intro.md`。

## 已知限制

- Java 索引用 tree-sitter 语法树，不是完整编译器。语法错误的文件会记录原因，已识别到的符号仍会保留。
- 限流和熔断都在单个 Java 进程内，重启后状态清空。
- 服务重启时，尚未完成的仓库解析会被标成失败，需要重新提交；停在等待回答的面试可以继续。
- 前端、配置文件和 XML 只建文件级索引，题目会更多落在 Java / Python 源码上。
- 只支持公开仓库，或用户自己上传的 zip。
- mock 模式只验证流程，不代表真实模型的出题和评分质量。
- 评分即使有得分点，模型判断“是否覆盖”仍可能和人不一致。程序会再检查回答是否只是复述题目或引用位置。

## 借鉴了哪些思路

只借鉴思路，没有复制这些项目的代码或提示词：

- 题目引用由程序校验、失败后重试：参考了 repo-interviewer 一类项目的做法。
- 每题预先写得分点，评分返回覆盖和遗漏：同样来自这类“对照代码评分”的思路。
- 是否追问、等级和总分由代码规则决定：便于复盘时讲清楚。
- 追问针对含糊、缺细节的回答，同一题最多两次：常见模拟面试做法。
- 简历技能和仓库实际用到的技术对照：扩展成 JD、简历、代码三方对照。
- 薄弱点下次优先练：V1 只做简单规则，不做间隔重复算法。
- 评分缺字段不能悄悄变成 0 分：防御性写法。
- 登录、JWT、Feign、SSE、checkpoint / interrupt、mock 模式：复用自己旧项目灵枢里已经跑通过的机制，业务改成面试，并去掉工单、审批、MCP 和多智能体工人。

同类项目里已经有人做“读仓库面试”。这里的差别在于把 JD 差距和可复核评分放在一起，而不是宣称首创。

## 安全

- zip 拒绝路径穿越、符号链接和异常压缩比。
- 限制仓库大小和文件数。
- 仓库地址只允许 `github.com` 和 `gitee.com`。
- 疑似密钥在入库和送进模型前脱敏。
- 业务数据按登录用户隔离。
