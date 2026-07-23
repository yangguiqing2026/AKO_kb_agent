# OAK Agent — 编码规则手册 v0.1

> 交付 Qoder 的编程规范与实现约束  
> 文档编号：OAK-RULE-001  |  状态：P0 基座编码规范

---

## 1. 项目结构（强制）

```
oak-agent/
├── pyproject.toml              # 依赖管理（poetry）
├── README.md
├── .oakrc.yaml                 # 用户配置（运行时读取）
│
├── oak/                        # 主包
│   ├── __init__.py
│   ├── __main__.py             # python -m oak 入口
│   ├── cli.py                  # CLI 命令（Typer）
│   ├── config.py               # Pydantic 配置模型
│   ├── state.py                # LangGraph 状态机
│   │
│   ├── core/                   # 核心引擎
│   │   ├── __init__.py
│   │   ├── ingestion.py        # Ingestion Engine
│   │   ├── digestion.py        # Digestion Engine
│   │   ├── fermentation.py     # Fermentation Engine
│   │   └── vault.py            # Vault Manager
│   │
│   ├── models/                 # 数据模型（Pydantic）
│   │   ├── __init__.py
│   │   ├── document.py         # Document / Chunk / Entity
│   │   ├── tag.py              # Tag / Taxonomy
│   │   └── moc.py              # MOC 模型
│   │
│   ├── llm/                    # LLM 封装层
│   │   ├── __init__.py
│   │   ├── router.py           # LLM 路由（Ollama / Kimi）
│   │   ├── ollama_client.py    # Ollama 本地调用
│   │   └── kimi_client.py      # Kimi API 调用
│   │
│   ├── vector/                 # 向量层
│   │   ├── __init__.py
│   │   ├── chroma_store.py     # ChromaDB 封装
│   │   └── embedder.py         # 嵌入封装（nomic-embed-text）
│   │
│   ├── graph/                  # 知识图谱（可选 P1）
│   │   ├── __init__.py
│   │   └── entity_graph.py     # NetworkX / 轻量图
│   │
│   ├── utils/                  # 工具
│   │   ├── __init__.py
│   │   ├── file_utils.py       # 文件操作、哈希
│   │   ├── text_utils.py       # 文本清洗、分块
│   │   └── logging.py          # loguru 配置
│   │
│   └── templates/              # Jinja2 模板
│       ├── article.md.j2
│       ├── meeting.md.j2
│       └── moc.md.j2
│
├── tests/                      # 测试（pytest）
│   ├── test_ingestion.py
│   ├── test_digestion.py
│   └── test_vault.py
│
└── scripts/                    # 辅助脚本
    └── install_ollama_models.sh
```

---

## 2. 命名规范（强制执行）

### 2.1 通用规则

| 项目 | 规范 | 示例 |
|------|------|------|
| 模块 | 小写 + 下划线 | `fermentation.py` |
| 类 | 大驼峰 | `FermentationEngine` |
| 函数 | 小写 + 下划线 | `compute_fermentation_score` |
| 常量 | 全大写 | `MAX_CHUNK_SIZE = 512` |
| 私有 | 下划线前缀 | `_internal_hash` |
| 类型别名 | 大驼尾 + `T` | `DocumentT = Document` |
| 配置键 | 小写 + 下划线 | `similarity_threshold` |

### 2.2 特殊命名

```python
# 状态机节点函数必须以 _node 结尾
def ingestion_node(state: FermentationState) -> FermentationState: ...
def digestion_node(state: FermentationState) -> FermentationState: ...

# 引擎类必须以 Engine 结尾
class IngestionEngine: ...
class DigestionEngine: ...
class FermentationEngine: ...

# 事件处理器必须以 _handler 结尾
def on_file_created_handler(event): ...
def on_schedule_trigger_handler(event): ...
```

---

## 3. 类型约束（强制使用 Pydantic）

### 3.1 所有数据模型必须继承 BaseModel

```python
from pydantic import BaseModel, Field
from datetime import datetime
from typing import List, Optional
from enum import Enum

class TagType(str, Enum):
    TYPE = "type"
    DOMAIN = "domain"
    STATUS = "status"
    PRIORITY = "priority"
    SOURCE = "source"

class Tag(BaseModel):
    name: str = Field(..., min_length=1, max_length=50)
    category: TagType
    confidence: float = Field(..., ge=0.0, le=1.0)
    source: str = Field(default="rule", pattern="^(rule|embedding|llm|manual)$")
    
    class Config:
        frozen = True  # Tag 不可变，利于哈希

class Document(BaseModel):
    id: str = Field(..., pattern=r"^doc-[a-z0-9]{12}$")  # 严格 ID 格式
    title: str
    content: str
    source_path: Optional[str] = None
    ingestion_time: datetime = Field(default_factory=datetime.utcnow)
    tags: List[Tag] = Field(default_factory=list)
    embeddings: Optional[List[float]] = None
    outgoing_links: List[str] = Field(default_factory=list)
    incoming_links: List[str] = Field(default_factory=list)
    fermentation_score: float = Field(default=0.0, ge=0.0)
    
    @field_validator('id')
    @classmethod
    def validate_id(cls, v):
        if not v.startswith('doc-'):
            raise ValueError('ID must start with doc-')
        return v
```

### 3.2 配置模型必须可环境变量覆盖

```python
from pydantic_settings import BaseSettings
from pathlib import Path

class OAKConfig(BaseSettings):
    vault_path: Path = Field(default=Path.home() / "OAK_Vault")
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"
    
    class Config:
        env_prefix = "OAK_"        # 自动读取 OAK_VAULT_PATH 等环境变量
        yaml_file = ".oakrc.yaml"  # 同时支持 YAML 文件
```

---

## 4. 错误处理（强制）

### 4.1 自定义异常体系

```python
class OAKError(Exception):
    """基类"""
    pass

class IngestionError(OAKError):
    """摄入失败"""
    pass

class DigestionError(OAKError):
    """消化失败"""
    pass

class FermentationError(OAKError):
    """发酵失败"""
    pass

class VaultError(OAKError):
    """仓库操作失败"""
    pass

class LLMError(OAKError):
    """LLM 调用失败"""
    pass
```

### 4.2 错误处理模式

```python
# 所有 LLM 调用必须有重试 + 回退
from tenacity import retry, stop_after_attempt, wait_exponential

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=4, max=10),
    retry=retry_if_exception_type(LLMError),
    reraise=True
)
def call_llm_with_retry(prompt: str) -> str:
    try:
        return ollama_client.generate(prompt)
    except Exception as e:
        logger.warning(f"Ollama 失败，尝试回退到 Kimi: {e}")
        return kimi_client.generate(prompt)  # 自动回退

# 所有文件操作必须原子化
from contextlib import contextmanager
import tempfile
import os

@contextmanager
def atomic_write(filepath: Path):
    """原子写入：先写临时文件，再 rename"""
    tmp = filepath.with_suffix(filepath.suffix + ".tmp")
    try:
        yield tmp
        tmp.rename(filepath)
    except Exception:
        if tmp.exists():
            tmp.unlink()
        raise
```

---

## 5. 日志规范（强制使用 loguru）

```python
from loguru import logger
import sys

# 配置：必须包含结构化字段
logger.configure(
    handlers=[
        {
            "sink": sys.stdout,
            "format": "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | <level>{message}</level>",
            "level": "INFO",
        },
        {
            "sink": "logs/oak_{time:YYYY-MM-DD}.log",
            "rotation": "00:00",
            "retention": "30 days",
            "format": "{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
            "level": "DEBUG",
        }
    ]
)

# 使用规范：每个 Engine 入口必须打结构化日志
class IngestionEngine:
    def ingest_file(self, path: Path) -> Document:
        logger.info("ingestion_start", file=str(path), size=path.stat().st_size)
        try:
            doc = self._process(path)
            logger.info("ingestion_success", doc_id=doc.id, tags=len(doc.tags))
            return doc
        except Exception as e:
            logger.error("ingestion_failed", file=str(path), error=str(e))
            raise IngestionError from e
```

---

## 6. 异步约束

```python
# 文件监控（watchdog）使用同步回调
# LLM 调用使用异步 aiohttp 以并发处理批量
# 向量库操作使用同步（ChromaDB 本地版线程安全）

# 批量消化必须并发
import asyncio
from concurrent.futures import ThreadPoolExecutor

class DigestionEngine:
    def __init__(self):
        self.executor = ThreadPoolExecutor(max_workers=4)
    
    async def digest_batch(self, docs: List[Document]) -> List[Document]:
        tasks = [self._digest_single(doc) for doc in docs]
        return await asyncio.gather(*tasks)
```

---

## 7. 测试规范（强制）

```python
# 所有 Engine 必须有单元测试
import pytest
from oak.core.ingestion import IngestionEngine
from oak.core.digestion import DigestionEngine

class TestIngestionEngine:
    def test_ingest_markdown(self, tmp_path):
        engine = IngestionEngine(vault_path=tmp_path)
        test_file = tmp_path / "test.md"
        test_file.write_text("# 测试\n\n内容")
        
        doc = engine.ingest_file(test_file)
        
        assert doc.id.startswith("doc-")
        assert doc.title == "测试"
        assert doc.content == "内容"
    
    def test_ingest_duplicate(self, tmp_path):
        """相同内容哈希必须去重"""
        ...

class TestDigestionEngine:
    def test_tag_inference(self):
        engine = DigestionEngine()
        doc = Document(title="陶粒墙板结构设计", content="...")
        
        doc = engine.digest(doc)
        
        tag_names = [t.name for t in doc.tags]
        assert "project" in tag_names or "tech" in tag_names
```

---

## 8. 配置热加载

```python
# 配置变更必须自动感知，无需重启
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class ConfigReloader(FileSystemEventHandler):
    def __init__(self, config_path: Path, callback):
        self.config_path = config_path
        self.callback = callback
    
    def on_modified(self, event):
        if Path(event.src_path) == self.config_path:
            logger.info("config_reloaded", path=str(self.config_path))
            self.callback()
```

---

## 9. 性能约束

| 指标 | 约束 | 验证方式 |
|------|------|----------|
| 单文件摄入 | < 100ms | 单元测试断言 |
| 单文件消化（LLM） | < 5s | 超时告警 |
| 批量消化并发 | ≤ 4 线程 | 线程池上限 |
| 向量检索 | < 200ms | 定时探针 |
| 内存占用 | < 1GB | 进程监控 |
| 日志保留 | 30 天 | 自动轮转 |

---

## 10. CLI 接口设计

```bash
# 初始化 Vault
oak init --path D:/Obsidian/OAK_Vault

# 手动触发摄入
oak ingest --source D:/Downloads/待整理

# 手动触发消化
oak digest --inbox

# 手动触发发酵
oak ferment --depth daily

# 查看状态
oak status

# 交互式管理（可选 P1）
oak dashboard

# 后台服务（常驻）
oak daemon --config .oakrc.yaml
```

---

## 11. 与 Obsidian 的兼容性规则

1. **Frontmatter 必须使用标准 YAML**，Obsidian 原生解析
2. **双向链接使用 `[[文件名]]` 格式**，不含扩展名
3. **标签使用 `#标签名` 格式**，避免 Obsidian 的嵌套标签冲突
4. **文件名中禁止特殊字符**：`\/:*?"<>|`  → 自动替换为 `-`
5. **图片附件使用 Wiki 链接**：`![[图片.png]]`
6. **MOC 文件必须包含 `MOC` 标签**，便于 Obsidian 查询

---

*规则结束 — Qoder 据此编写代码，任何偏离必须标注理由*
