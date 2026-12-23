"""对照用的代码证据检索。

规则（面试时可以这样讲）：
1. 每条 JD 要求先对应到若干“技术点”，例如“熟悉 MySQL，了解索引优化”对应 MySQL。
2. 程序在三类位置里找技术点：
   - 使用：源码里的 import、类型、注解、调用，SQL 文件里的建表语句；
   - 配置：application.yml、docker-compose 等配置文件里的连接配置；
   - 声明：pom.xml、requirements.txt 等依赖文件里的依赖声明。
3. 有“使用”或“配置”才算代码里有实现；只有依赖声明时如实标成“只声明未使用”，不算已实现。
4. 技术点不在下面的对照表里时，只按英文技术名词在类名、方法名和源码里做整词匹配，
   不再因为“这是 Java 文件”就把所有 Java 类都算成相关。
5. 模型只看程序找到的证据，判断简历是否体现；程序找到使用证据时，结果不能是“代码里找不到”。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from app.topic_match import is_test_path

# name: 技术点名称
# req: 要求文字里出现这些词就认为要求涉及该技术点
# use: 源码 / SQL 里的使用特征
# config: 配置文件里的特征
# decl: 依赖文件里的特征
TECHS: List[Dict[str, Any]] = [
    {"name": "Spring Boot", "req": ["spring boot", "springboot", "spring"],
     "use": [r"org\.springframework\.boot", r"@SpringBootApplication\b", r"@RestController\b", r"@SpringBootTest\b"],
     "decl": [r"spring-boot"]},
    {"name": "REST 接口", "req": ["rest", "接口开发", "接口设计"],
     "use": [r"@RestController\b", r"@(Get|Post|Put|Delete|Patch|Request)Mapping\b", r"@(app|router)\.(get|post|put|delete)\(", r"APIRouter\("],
     "decl": []},
    {"name": "Java", "req": ["java"], "use": [], "decl": [], "language": "java"},
    {"name": "Python", "req": ["python"], "use": [], "decl": [], "language": "python"},
    {"name": "MySQL", "req": ["mysql"],
     "use": [r"jdbc:mysql", r"mysql-connector", r"pymysql", r"\bJdbcTemplate\b", r"jdbc\.core", r"\bJpaRepository\b", r"BaseMapper\b", r"mysqlclient"],
     "config": [r"jdbc:mysql", r"MYSQL_"],
     "decl": [r"mysql"]},
    {"name": "RabbitMQ", "req": ["rabbitmq", "rabbit"],
     "use": [r"springframework\.amqp", r"@RabbitListener\b", r"\bRabbitTemplate\b", r"\bpika\b", r"\baio_pika\b"],
     "config": [r"rabbitmq", r"RABBITMQ_"],
     "decl": [r"amqp", r"rabbit", r"pika"]},
    {"name": "Kafka", "req": ["kafka"],
     "use": [r"springframework\.kafka", r"@KafkaListener\b", r"\bKafkaTemplate\b", r"\bkafka\b"],
     "config": [r"kafka"],
     "decl": [r"kafka"]},
    {"name": "Redis", "req": ["redis"],
     "use": [r"\bStringRedisTemplate\b", r"\bRedisTemplate\b", r"springframework\.data\.redis", r"\bRedisson", r"\bJedis\b", r"^\s*(import|from)\s+redis\b", r"\baioredis\b"],
     "config": [r"^\s*redis:", r"REDIS_HOST"],
     "decl": [r"redis"]},
    {"name": "消息队列", "req": ["消息队列", "mq"],
     "use": [r"springframework\.amqp", r"@RabbitListener\b", r"springframework\.kafka", r"@KafkaListener\b", r"\bRocketMQ", r"\bpika\b"],
     "decl": [r"amqp", r"kafka", r"rocketmq"]},
    {"name": "缓存", "req": ["缓存"],
     "use": [r"@Cacheable\b", r"@EnableCaching\b", r"\bCacheManager\b", r"\bRedisTemplate\b", r"\bStringRedisTemplate\b"],
     "decl": [r"starter-cache", r"caffeine", r"redis"]},
    {"name": "FastAPI", "req": ["fastapi"],
     "use": [r"^\s*(from|import)\s+fastapi\b", r"\bFastAPI\("],
     "decl": [r"fastapi"]},
    {"name": "RAG / 向量检索", "req": ["rag", "向量", "检索增强", "embedding"],
     "use": [r"\bmilvus", r"\bMilvus", r"embedding", r"Embedding", r"vector_store", r"hybrid_search", r"\bfaiss\b", r"\bchromadb\b"],
     "decl": [r"milvus", r"pymilvus", r"faiss", r"chroma"]},
    {"name": "Milvus", "req": ["milvus"], "use": [r"(?i)milvus"], "decl": [r"(?i)milvus"]},
    {"name": "MongoDB", "req": ["mongodb", "mongo"],
     "use": [r"\bpymongo\b", r"\bMongoClient\b", r"springframework\.data\.mongodb", r"\bMongoTemplate\b"],
     "config": [r"(?i)^\s*mongo"], "decl": [r"(?i)mongo"]},
    {"name": "Elasticsearch", "req": ["elasticsearch", "es 检索", "全文检索"],
     "use": [r"(?i)elasticsearch"], "config": [r"(?i)elasticsearch"], "decl": [r"(?i)elasticsearch"]},
    {"name": "Docker", "req": ["docker", "容器化"],
     "use": [r"(?im)^\s*FROM\s+\S+"], "config": [r"(?im)^\s*(image|build):"], "decl": [], "docker": True},
    {"name": "MyBatis", "req": ["mybatis"], "use": [r"(?i)mybatis"], "decl": [r"(?i)mybatis"]},
    {"name": "Vue", "req": ["vue"], "use": [], "decl": [r"\"vue\""], "vue": True},
    {"name": "LangGraph", "req": ["langgraph"], "use": [r"\blanggraph\b"], "decl": [r"langgraph"]},
    {"name": "LangChain", "req": ["langchain"], "use": [r"\blangchain"], "decl": [r"langchain"]},
    {"name": "JWT", "req": ["jwt"], "use": [r"(?i)\bjwt", r"\bJwts\b"], "decl": [r"(?i)jwt"]},
    {"name": "MinIO / 对象存储", "req": ["minio", "对象存储", "oss"], "use": [r"(?i)minio"], "decl": [r"(?i)minio"]},
    {"name": "PostgreSQL", "req": ["postgresql", "postgres", "pg"], "use": [r"(?i)postgres", r"\bpsycopg"], "decl": [r"(?i)postgres", r"psycopg"]},
    {"name": "Nginx", "req": ["nginx"], "use": [], "config": [], "decl": []},
    {"name": "Kubernetes", "req": ["kubernetes", "k8s"], "use": [r"(?i)kubernetes"], "config": [r"(?i)kubernetes"], "decl": [r"(?i)kubernetes"]},
    {"name": "gRPC", "req": ["grpc"], "use": [r"(?i)grpc"], "decl": [r"(?i)grpc"]},
    {"name": "Spring Cloud / 微服务", "req": ["spring cloud", "微服务", "eureka", "nacos", "feign"],
     "use": [r"springframework\.cloud", r"@FeignClient\b", r"@EnableEureka", r"(?i)nacos"], "decl": [r"spring-cloud"]},
    {"name": "Celery", "req": ["celery"], "use": [r"\bcelery\b"], "decl": [r"celery"]},
    {"name": "SSE / 流式输出", "req": ["sse", "流式"],
     "use": [r"\bSSE\b", r"SseEmitter", r"text/event-stream", r"EventSource", r"StreamingResponse"], "decl": []},
    {"name": "权限", "req": ["权限", "鉴权", "认证", "登录"],
     "use": [r"(?i)permission", r"(?i)\bacl\b", r"(?i)\bauth", r"(?i)tenant", r"(?i)\brole"], "decl": []},
    {"name": "SQL / 数据库", "req": ["sql", "数据库"],
     "use": [r"\bJdbcTemplate\b", r"\bJpaRepository\b", r"jdbc:", r"CREATE TABLE"], "decl": [r"jdbc", r"mysql", r"postgres"]},
]

DECL_FILES = ("pom.xml", "build.gradle", "build.gradle.kts", "requirements", "pyproject.toml", "package.json")
CONFIG_SUFFIX = (".yml", ".yaml", ".properties")

ROLE_STARTUP = "startup"
ROLE_CONFIG = "config"
ROLE_DATA = "data"
ROLE_BUSINESS = "business"


def _compile(patterns: List[str]) -> List[Any]:
    return [re.compile(p, re.M) for p in patterns]


def matched_techs(requirement: str) -> List[Dict[str, Any]]:
    lower = (requirement or "").lower()
    hits = []
    for tech in TECHS:
        for key in tech["req"]:
            if key.isascii():
                if re.search(r"(?<![a-z0-9])" + re.escape(key) + r"(?![a-z0-9])", lower):
                    hits.append(tech)
                    break
            elif key in lower:
                hits.append(tech)
                break
    names = {t["name"] for t in hits}
    # “消息队列”“缓存”是泛称；要求里已经点名 RabbitMQ / Redis 时按点名的技术判断
    if "RabbitMQ" in names or "Kafka" in names:
        hits = [t for t in hits if t["name"] != "消息队列"]
    if "Redis" in names:
        hits = [t for t in hits if t["name"] != "缓存"]
    if "MySQL" in names or "PostgreSQL" in names:
        hits = [t for t in hits if t["name"] != "SQL / 数据库"]
    if "Milvus" in names:
        hits = [t for t in hits if t["name"] != "RAG / 向量检索"]
    if "Spring Boot" in names:
        hits = [t for t in hits if t["name"] != "Java"]
    if "FastAPI" in names:
        hits = [t for t in hits if t["name"] != "Python"]
    return hits


GENERIC_STOP = {
    "and", "or", "the", "to", "of", "in", "with", "java", "python", "spring", "boot", "api", "web",
    "ai", "llm", "app", "code", "git",
}
CN_STOP = {
    "了解", "熟悉", "掌握", "能够", "独立", "开发", "使用", "相关", "经验", "优先", "能力", "具备", "以上", "以及",
    "包括", "至少", "一种", "常用", "基本", "原理", "技术", "框架", "工具", "良好", "一定", "有", "的", "和",
    "或", "等", "及", "能", "会", "者", "优先考虑", "实习", "专业", "以上学历", "沟通", "学习", "理解", "项目",
    "设计", "实现", "问题", "常见", "熟练", "精通", "有较强", "较强", "责任心", "团队", "协作", "精神",
}


def generic_words(requirement: str) -> List[str]:
    """要求里的技术名词：英文单词，以及去掉常见虚词后的中文词。"""
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9_.+#-]{1,}", requirement or "")]
    words = [w for w in words if w.lower() not in GENERIC_STOP]
    for chunk in re.findall(r"[\u4e00-\u9fff]+", requirement or ""):
        piece = chunk
        for stop in sorted(CN_STOP, key=len, reverse=True):
            piece = piece.replace(stop, " ")
        words.extend([x for x in piece.split() if len(x) >= 2])
    return list(dict.fromkeys(words))


def _file_kind(path: str) -> str:
    name = path.replace("\\", "/").split("/")[-1].lower()
    if any(name.startswith(d) or name == d for d in DECL_FILES):
        return "decl"
    if name.endswith(CONFIG_SUFFIX):
        return "config"
    if name == "dockerfile" or name.endswith(".sql"):
        return "use"
    return "other"


def symbol_role(symbol: Dict[str, Any], snippets: Optional[Dict[str, str]] = None) -> str:
    """判断符号是不是启动类、配置类、DTO/实体/常量这类不适合讲调用流程的代码。"""
    kind = symbol.get("symbol_kind") or symbol.get("kind") or ""
    name = symbol.get("symbol_name") or symbol.get("symbol") or ""
    owner = symbol.get("owner") or ""
    path = (symbol.get("file_path") or symbol.get("file") or "").replace("\\", "/")
    annotations = " ".join(symbol.get("annotations") or []) if isinstance(symbol.get("annotations"), list) else str(symbol.get("annotations") or "")
    stem = path.split("/")[-1].rsplit(".", 1)[0]
    cls = owner or name
    if kind == "记录":
        return ROLE_DATA
    if "SpringBootApplication" in annotations or (stem.endswith("Application") and not owner):
        return ROLE_STARTUP
    if owner and stem.endswith("Application"):
        return ROLE_STARTUP
    if "Configuration" in annotations or re.search(r"(Config|Configuration|Properties|Settings)$", cls):
        return ROLE_CONFIG
    if re.search(r"(DTO|Dto|VO|Vo|Request|Response|Entity|PO|DO|Constants?|Constant)$", cls) or "/entity/" in path or "/dto/" in path:
        return ROLE_DATA
    if snippets is not None and kind in {"类", "接口"}:
        lines = (snippets.get(path) or "").splitlines()
        body = lines[int(symbol.get("start_line") or 1) - 1: int(symbol.get("end_line") or 1)]
        methods = [b for b in body if re.search(r"\b(public|private|protected)\b.*\(", b) or re.match(r"\s*(async\s+)?def\s+", b)]
        fields = [b for b in body if re.search(r"\b(private|public)\b.*;", b) and "(" not in b]
        if methods and all(re.search(r"\b(get|set|is)[A-Z]\w*\(", m) or "this." in m for m in methods) and fields:
            return ROLE_DATA
    return ROLE_BUSINESS


def _owner_class_symbol(symbols: List[Dict[str, Any]], path: str, owner: str) -> Optional[Dict[str, Any]]:
    for s in symbols:
        if s.get("file_path") == path and s.get("symbol_name") == owner and s.get("symbol_kind") in {"类", "接口", "枚举", "记录"}:
            return s
    return None


def enclosing_symbol(symbols: List[Dict[str, Any]], path: str, line: int) -> Optional[Dict[str, Any]]:
    best = None
    for s in symbols:
        if s.get("file_path") != path or s.get("symbol_kind") == "文件":
            continue
        if int(s.get("start_line") or 0) <= line <= int(s.get("end_line") or 0):
            if best is None:
                best = s
                continue
            s_method = s.get("symbol_kind") == "方法"
            b_method = best.get("symbol_kind") == "方法"
            if s_method and not b_method:
                best = s
            elif s_method == b_method and (int(s["end_line"]) - int(s["start_line"])) < (int(best["end_line"]) - int(best["start_line"])):
                best = s
    return best


def _item(symbol: Optional[Dict[str, Any]], path: str, line: int, level: str, tech: str, text: str) -> Dict[str, Any]:
    if symbol:
        item = {
            "file": path,
            "start": int(symbol["start_line"]),
            "end": int(symbol["end_line"]),
            "symbol": symbol["symbol_name"],
            "owner": symbol.get("owner") or "",
            "kind": symbol.get("symbol_kind") or "",
        }
    else:
        item = {"file": path, "start": line, "end": line, "symbol": path.split("/")[-1], "owner": "", "kind": "文件"}
    item["level"] = level
    item["tech"] = tech
    item["line"] = line
    item["text"] = text.strip()[:160]
    return item


def _camel_tokens(name: str) -> List[str]:
    out = []
    for part in re.findall(r"[A-Za-z0-9]+", name or ""):
        out.append(part.lower())
        out.extend(x.lower() for x in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+", part))
    return out


def _word_in_name(word: str, name: str) -> bool:
    """名字匹配按驼峰/下划线拆词，SSE 能对上 SSEEvent，但不会把 process 里的 sse 算进去。"""
    w = word.lower()
    return w in _camel_tokens(name) or (len(w) >= 4 and w in (name or "").lower() and "_" in (name or ""))


def _name_matches(name: str, tech: Dict[str, Any], patterns: List[Any]) -> bool:
    if any(p.search(name) for p in patterns):
        # 正则直接命中时，短词仍要确认是完整的一段，避免 process 命中 sse
        short = [k for k in tech["req"] if k.isascii() and len(k) <= 3]
        if short and not any(k in _camel_tokens(name) for k in short):
            return any(p.search(name) for p in patterns if not any(k in p.pattern.lower() for k in short))
        return True
    if any(_word_in_name(k, name) for k in tech["req"] if k.isascii()):
        return True
    # 下划线命名里的短词：build_acl_expr 里的 acl
    tokens = set(_camel_tokens(name))
    for p in patterns:
        lit = re.sub(r"\(\?i\)|\\b", "", p.pattern).lower()
        if lit.isalpha() and lit in tokens:
            return True
    return False


def _is_constructor(symbol: Optional[Dict[str, Any]]) -> bool:
    if not symbol or symbol.get("symbol_kind") != "方法":
        return False
    owner = symbol.get("owner") or ""
    return bool(owner) and symbol.get("symbol_name") == owner


def _business_methods(symbols: List[Dict[str, Any]], path: str, snippets: Dict[str, str],
                      after: int = 0) -> List[Dict[str, Any]]:
    out = []
    for s in symbols:
        if s.get("file_path") != path or s.get("symbol_kind") != "方法" or _is_constructor(s):
            continue
        if int(s.get("start_line") or 0) < after:
            continue
        if symbol_role(s, snippets) != ROLE_BUSINESS:
            continue
        out.append(s)
    out.sort(key=lambda s: int(s["start_line"]))
    return out


def _attribute(symbols: List[Dict[str, Any]], path: str, line: int) -> Optional[Dict[str, Any]]:
    """把命中的行归到能讲清楚的符号上。

    - 命中在某个方法里：就是这个方法；
    - 命中在 import、字段、构造方法上：改用同一个类里随后的第一个业务方法
      （构造方法注入的依赖，通常在这些方法里使用）；
    - 找不到业务方法时保留原来的符号。
    """
    sym = enclosing_symbol(symbols, path, line)
    if sym and sym.get("symbol_kind") == "方法" and not _is_constructor(sym):
        return sym
    owner = None
    if sym:
        owner = sym.get("symbol_name") if sym.get("symbol_kind") != "方法" else sym.get("owner")
    methods = _business_methods(symbols, path, {}, after=line if sym is None or sym.get("symbol_kind") == "文件" else 0)
    if owner:
        owned = [m for m in methods if (m.get("owner") or "") == owner]
        if owned:
            methods = owned
    if methods:
        later = [m for m in methods if int(m["start_line"]) >= line]
        return (later or methods)[0]
    return sym


def _scan_lines(text: str, patterns: List[Any]) -> List[tuple]:
    found = []
    for no, line in enumerate((text or "").splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith(("#", "//", "*", "/*", "<!--")):
            continue  # 注释和文档字符串里的提法不算使用证据
        if any(p.search(line) for p in patterns):
            found.append((no, line))
    return found


def find_evidence(requirement: str, files: List[Dict[str, Any]], symbols: List[Dict[str, Any]],
                  snippets: Dict[str, str], aux_texts: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """返回 {level: used|declared_only|none, techs: [...], used: [...], declared: [...]}。"""
    aux_texts = aux_texts or {}
    techs = matched_techs(requirement)
    used: List[Dict[str, Any]] = []
    declared: List[Dict[str, Any]] = []
    source_files = {p: t for p, t in (snippets or {}).items() if not is_test_path(p)}

    if techs:
        for tech in techs:
            if tech.get("language"):
                lang = tech["language"]
                cands = [s for s in symbols if s.get("language") == lang and s.get("symbol_kind") == "方法"
                         and not is_test_path(s.get("file_path") or "") and s.get("symbol_name") != (s.get("owner") or "")
                         and int(s.get("end_line") or 0) - int(s.get("start_line") or 0) >= 4]
                for s in cands[:40]:
                    used.append(_item(s, s["file_path"], int(s["start_line"]), "used", tech["name"], ""))
                continue
            use_p = _compile(tech.get("use") or [])
            cfg_p = _compile(tech.get("config") or [])
            decl_p = _compile(tech.get("decl") or [])
            if tech.get("docker"):
                for f in files:
                    p = f.get("file_path") or ""
                    if p.split("/")[-1].lower() == "dockerfile" or "docker-compose" in p:
                        used.append(_item(None, p, 1, "config", tech["name"], ""))
                continue
            if tech.get("vue"):
                for f in files:
                    p = f.get("file_path") or ""
                    if p.endswith(".vue"):
                        used.append(_item(None, p, 1, "used", tech["name"], ""))
            # 类名、方法名上的特征也算使用证据，例如 SSEEvent、PermissionService
            if use_p:
                for sym in symbols:
                    spath = sym.get("file_path") or ""
                    if sym.get("symbol_kind") == "文件" or is_test_path(spath):
                        continue
                    sname = sym.get("symbol_name") or ""
                    if _name_matches(sname, tech, use_p):
                        target = sym
                        if _is_constructor(sym):
                            ms = [m for m in _business_methods(symbols, spath, {}) if (m.get("owner") or "") == (sym.get("owner") or "")]
                            target = ms[0] if ms else sym
                        used.append(_item(target, spath, int(target["start_line"]), "used", tech["name"], sname))
                for path, text in source_files.items():
                    for line, content in _scan_lines(text, use_p):
                        sym = _attribute(symbols, path, line)
                        used.append(_item(sym, path, line, "used", tech["name"], content))
            for path, text in aux_texts.items():
                if is_test_path(path):
                    continue
                kind = _file_kind(path)
                if kind == "decl":
                    for line, content in _scan_lines(text, decl_p + use_p):
                        declared.append(_item(None, path, line, "declared", tech["name"], content))
                elif kind == "config":
                    pats = cfg_p + use_p
                    for line, content in _scan_lines(text, pats):
                        used.append(_item(None, path, line, "config", tech["name"], content))
                elif kind == "use" and use_p:
                    for line, content in _scan_lines(text, use_p):
                        used.append(_item(None, path, line, "used", tech["name"], content))
    else:
        # 不在对照表里的要求：只拿技术名词做整词匹配，不因为语言相同就算相关
        words = generic_words(requirement)
        for word in words:
            pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(word) + r"(?![A-Za-z0-9])", re.I)
            for path, text in source_files.items():
                for line, content in _scan_lines(text, [pat]):
                    sym = _attribute(symbols, path, line)
                    used.append(_item(sym, path, line, "used", word, content))
            # 类名、方法名本身就是证据；没有源码文本时（例如只给了符号表）也能判断
            for sym in symbols:
                path = sym.get("file_path") or ""
                if sym.get("symbol_kind") == "文件" or is_test_path(path):
                    continue
                if _word_in_name(word, sym.get("symbol_name") or ""):
                    target = sym
                    if _is_constructor(sym) or sym.get("symbol_kind") != "方法":
                        methods = [m for m in _business_methods(symbols, path, {}) if (m.get("owner") or "") == (sym.get("owner") or sym.get("symbol_name"))]
                        target = methods[0] if methods else sym
                    used.append(_item(target, path, int(target["start_line"]), "used", word, sym.get("symbol_name") or ""))
            for path, text in aux_texts.items():
                kind = _file_kind(path)
                for line, content in _scan_lines(text, [pat]):
                    if kind == "decl":
                        declared.append(_item(None, path, line, "declared", word, content))
                    elif kind in {"config", "use"}:
                        used.append(_item(None, path, line, "config", word, content))

    used = _dedup(_drop_import_duplicates(used))
    method_owners = {(i["file"], i.get("owner")) for i in used if i.get("kind") == "方法" and i.get("owner")}
    used = [i for i in used if not (i.get("kind") in {"类", "接口"} and (i["file"], i.get("symbol")) in method_owners)]
    used = [i for i in used if not _is_constructor({"symbol_kind": i.get("kind"), "symbol_name": i.get("symbol"), "owner": i.get("owner")})]
    declared = _dedup(declared)
    level = "used" if used else ("declared_only" if declared else "none")
    return {
        "level": level,
        "techs": [t["name"] for t in techs],
        "used": prefer_language(rank_evidence(used, symbols, snippets), requirement),
        "declared": declared,
    }


def _dedup(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen = set()
    out = []
    for item in items:
        key = (item["file"], item["symbol"], item["start"], item["level"])
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
    return out


def _drop_import_duplicates(items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """同一个符号既有 import 命中又有正文命中时，去掉 import 那条，证据文字才是真正使用的位置。"""
    def is_import(item):
        return bool(re.match(r"\s*(import|from)\s", item.get("text") or ""))
    body = {(i["file"], i["symbol"], i["start"]) for i in items if not is_import(i)}
    return [i for i in items if not is_import(i) or (i["file"], i["symbol"], i["start"]) not in body]


def rank_evidence(items: List[Dict[str, Any]], symbols: List[Dict[str, Any]],
                  snippets: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """业务方法优先，其次业务类，再到配置；启动类、DTO、实体排最后。源码优先于配置文件。"""
    role_rank = {ROLE_BUSINESS: 0, ROLE_CONFIG: 2, ROLE_DATA: 3, ROLE_STARTUP: 4}

    def key(item: Dict[str, Any]):
        path = item.get("file") or ""
        source = 0 if path.endswith((".java", ".py")) else 1
        role = symbol_role(item, snippets)
        method = 0 if item.get("kind") == "方法" else 1
        span = int(item.get("end") or 0) - int(item.get("start") or 0)
        # import 行落在类外时，符号是文件本身，排在有具体类和方法的证据后面
        file_level = 1 if item.get("kind") == "文件" else 0
        parts = path.lower().split("/")
        secondary = 1 if any(x in {"eval", "deploy", "scripts"} for x in parts) else 0
        ctor = 1 if _is_constructor({"symbol_kind": item.get("kind"), "symbol_name": item.get("symbol"), "owner": item.get("owner")}) else 0
        config_hit = 1 if item.get("level") == "config" else 0
        helper = 1 if str(item.get("symbol") or "").startswith("_") else 0
        return (source, file_level, secondary, role_rank.get(role, 1), ctor, helper, method, config_hit, -min(span, 80))

    return sorted(items, key=key)


def prefer_language(items: List[Dict[str, Any]], requirement: str) -> List[Dict[str, Any]]:
    """要求点名 Java 而没点名 Python 时，Java 证据排前面；反过来也一样。"""
    lower = (requirement or "").lower()
    wants_java = ("java" in lower or "spring" in lower) and "python" not in lower
    wants_python = ("python" in lower or "fastapi" in lower) and "java" not in lower and "spring" not in lower
    if not wants_java and not wants_python:
        return items
    suffix = ".java" if wants_java else ".py"
    return sorted(items, key=lambda i: 0 if (i.get("file") or "").endswith(suffix) else 1)


def public_ref(item: Dict[str, Any]) -> Dict[str, Any]:
    return {k: item.get(k) for k in ("file", "start", "end", "symbol", "owner", "kind")}


def describe_evidence(found: Dict[str, Any], limit: int = 8) -> str:
    lines = []
    for item in found["used"][:limit]:
        label = f"{item['owner']}.{item['symbol']}" if item.get("owner") else item["symbol"]
        where = "配置" if item["level"] == "config" else "使用"
        lines.append(f"- [{where}] {item['file']}:{item['line']} {label}（第 {item['start']}-{item['end']} 行） {item['text']}".rstrip())
    for item in found["declared"][:3]:
        lines.append(f"- [声明] {item['file']}:{item['line']} {item['text']}".rstrip())
    if not lines:
        lines.append("- 程序在索引、源码、配置和依赖文件里都没有找到相关证据")
    return "\n".join(lines)
