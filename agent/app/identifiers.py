"""从回答里抽出类名、方法名，到索引里核对。查不到的单独列出来，供复盘。"""

from __future__ import annotations

import re
from typing import Dict, Iterable, List, Set

CLASS_RE = re.compile(r"\b([A-Z][A-Za-z0-9]{2,})\b")
BACKTICK_RE = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)`")
CALL_RE = re.compile(r"\b([a-z][A-Za-z0-9]{2,})\s*\(")

SKIP = {
    "JSON", "HTTP", "HTTPS", "SSE", "JWT", "API", "SQL", "PDF", "XML", "HTML",
    "CSS", "URL", "URI", "DTO", "VO", "ID", "OK", "AI", "LLM", "RAG", "JD",
    "Java", "Python", "Vue", "Spring", "Boot", "MySQL", "Redis", "Docker",
    "GitHub", "Gitee", "Mock", "True", "False", "None", "String", "Override",
    # 常见框架和标准库里的名字不在项目索引里，但回答里提到它们不代表编造了项目代码
    "SpringBootApplication", "SpringBootConfiguration", "EnableAutoConfiguration", "ComponentScan",
    "SpringApplication", "ConfigurableApplicationContext", "ApplicationContext", "EnableCaching",
    "EnableScheduling", "EnableFeignClients", "EnableEurekaServer", "Configuration", "Component",
    "RestController", "RequestMapping", "Autowired", "Service", "Repository", "Transactional",
    "Bean", "Controller", "GetMapping", "PostMapping", "RequestBody", "RequestParam",
    "Tomcat", "MVC", "MyBatis", "JVM", "HTTPException", "FastAPI",
    # 常见框架、标准库和协议里的名字
    "SseEmitter", "ResponseEntity", "ResponseBodyEmitter", "MediaType", "StreamingResponse",
    "JdbcTemplate", "RabbitTemplate", "StringRedisTemplate", "RedisTemplate", "KafkaTemplate",
    "RabbitListener", "KafkaListener", "RestTemplate", "WebClient", "ObjectMapper", "HashMap",
    "ArrayList", "Optional", "CompletableFuture", "RuntimeException", "IllegalArgumentException",
    "IOException", "Exception", "Override", "Slf4j", "Logger", "PostMapping", "DeleteMapping",
    "PutMapping", "PathVariable", "RequestHeader", "CrossOrigin", "EnableCaching", "Cacheable",
    "CacheEvict", "BaseModel", "BackgroundTasks", "APIRouter", "Depends", "JSONResponse",
    "StateGraph", "LangGraph", "LangChain", "ChatOpenAI", "MilvusClient", "Pydantic",
    "EXPLAIN", "InnoDB", "SELECT", "WHERE", "LIMIT", "UUID", "UTF", "CPU", "GPU",
    # 消息队列等技术的概念名词，是技术术语，不是项目里的类名
    "Kafka", "RabbitMQ", "Rabbit", "Topic", "Partition", "Consumer", "Group", "Offset", "Broker",
    "Producer", "Exchange", "Queue", "RocketMQ", "MongoDB", "Elasticsearch", "Nginx",
}


def extract_identifiers(answer: str) -> List[str]:
    found: List[str] = []
    seen: Set[str] = set()
    for pattern in (BACKTICK_RE, CLASS_RE, CALL_RE):
        for name in pattern.findall(answer or ""):
            if name in SKIP or name in seen:
                continue
            seen.add(name)
            found.append(name)
    return found


def check_identifiers(answer: str, symbol_names: Iterable[str]) -> Dict[str, List[str]]:
    names = set(symbol_names)
    mentioned = extract_identifiers(answer)
    known = [name for name in mentioned if name in names]
    unknown = [name for name in mentioned if name not in names]
    return {"mentioned": mentioned, "known": known, "unknown": unknown}
