# OAK Agent — Obsidian Auto-Knowledge Agent

> 基于 Karpathy "压缩即智能" 哲学的自主知识发酵系统

OAK Agent 将你的知识库视为一个**活的发酵罐**：自动摄入散落内容、智能提取结构化信息、让知识自行产生连接，最终结晶为高密度的 Map of Content (MOC)。

---

## 核心特性

- **自动摄入** — 监控指定目录，自动将新文件摄入到 Inbox 暂存区，内容哈希去重
- **智能消化** — LLM 驱动的摘要生成、实体提取、标签推断（Rule → Embedding → LLM 三层）
- **知识发酵** — 关联发现（向量邻居 + 实体共现 + 语义桥接）、MOC 自动生成、知识蒸馏
- **自动分类归档** — 根据 LLM 分析结果，自动将文件分类移动到 `D:\AG_docs` 下的领域文件夹
- **bge-m3 三向量** — Dense + Sparse + ColBERT 混合检索，兼容现有 AKO_knowledge 知识库
- **Obsidian 兼容** — 标准 YAML Frontmatter、`[[双向链接]]`、`#标签` 格式
- **LLM 双通道** — Ollama 本地优先，MiniMax 远程自动回退
- **配置热加载** — 修改 `.oakrc.yaml` 无需重启

---

## 项目结构

```
oak-agent/
├── pyproject.toml              # 依赖管理 (poetry)
├── .oakrc.yaml                 # 用户配置
├── oak/                        # 主包
│   ├── __init__.py
│   ├── __main__.py             # python -m oak 入口
│   ├── cli.py                  # CLI 命令 (Typer)
│   ├── config.py               # Pydantic 配置模型
│   ├── state.py                # LangGraph 状态机
│   ├── exceptions.py           # 自定义异常体系
│   │
│   ├── core/                   # 核心引擎
│   │   ├── ingestion.py        # 摄入引擎
│   │   ├── digestion.py        # 消化引擎
│   │   ├── fermentation.py     # 发酵引擎
│   │   ├── pipeline.py         # 自动处理管线
│   │   ├── organizer.py        # 文件分类归档器
│   │   └── vault.py            # Vault 管理器
│   │
│   ├── models/                 # 数据模型 (Pydantic)
│   │   ├── document.py         # Document / Chunk / Entity
│   │   ├── tag.py              # Tag / TagType / Taxonomy
│   │   └── moc.py              # MOC 模型
│   │
│   ├── llm/                    # LLM 封装层
│   │   ├── router.py           # LLM 路由 (Ollama → MiniMax)
│   │   ├── ollama_client.py    # Ollama 本地调用
│   │   ├── minimax_client.py   # MiniMax API 调用
│   │   ├── prompts.py          # 提示词注册表
│   │   └── output_parser.py    # JSON 解析 + Schema 校验
│   │
│   ├── vector/                 # 向量层
│   │   ├── embedder.py         # bge-m3 三向量嵌入
│   │   └── chroma_store.py     # ChromaDB 封装
│   │
│   ├── graph/                  # 知识图谱
│   │   └── entity_graph.py     # NetworkX 实体图
│   │
│   ├── utils/                  # 工具
│   │   ├── file_utils.py       # 文件操作、哈希、原子写入
│   │   ├── text_utils.py       # 文本清洗、分块
│   │   └── logging.py          # loguru 配置
│   │
│   ├── prompts/                # 提示词 YAML 文件
│   │   ├── summarize_document.yaml
│   │   ├── infer_tags.yaml
│   │   ├── discover_links.yaml
│   │   ├── generate_moc.yaml
│   │   └── distill_knowledge.yaml
│   │
│   └── templates/              # Jinja2 模板
│       ├── article.md.j2
│       ├── meeting.md.j2
│       └── moc.md.j2
│
├── tests/                      # 测试 (pytest)
│   ├── test_ingestion.py
│   ├── test_digestion.py
│   └── test_vault.py
│
└── scripts/
    ├── auto_pipeline.py        # 独立自动管线脚本
    └── install_ollama_models.sh
```

---

## 快速开始

### 1. 安装依赖

```bash
# 使用 poetry
poetry install

# 或使用 pip
pip install -e .
```

### 2. 安装 Ollama 模型

```bash
# 嵌入模型
ollama pull bge-m3

# LLM 模型
ollama pull qwen2.5:7b
```

### 3. 初始化 Vault

```bash
oak init --path D:/AKO_knowledge
```

### 4. 开始使用

```bash
# 摄入单个文件
oak ingest D:/Downloads/某篇笔记.md

# 摄入整个目录
oak ingest D:/Downloads/待整理

# 扫描目录 → 分析 → 写入 Obsidian → 入知识库 → 分类归档到 D:\AG_docs
oak scan D:/Documents

# 快速分类（仅规则，不用 LLM）
oak organize D:/Documents --quick

# 完整分类（LLM 分析 + 归档）
oak organize D:/Documents

# 查看状态
oak status

# 启动后台常驻服务（自动监控文件变动）
oak daemon
```

---

## 配置说明

编辑 `.oakrc.yaml`：

```yaml
oak:
  vault_path: "D:/AKO_knowledge"

ingestion:
  monitor_paths:
    - "D:/Downloads/待整理"
  file_extensions: [".md", ".txt", ".pdf"]
  inbox_ttl_days: 7

digestion:
  embedding_model: "bge-m3"
  chunk_size: 512
  llm_endpoint: "http://localhost:11434"
  llm_model: "qwen2.5:7b"
  fallback_llm:
    provider: "minimax"
    model: "abab6.5s-chat"
    api_key: "your-api-key"

fermentation:
  similarity_threshold: 0.72
  auto_link: true

organizer:
  docs_path: "D:/AG_docs"        # 分类归档根目录
  mode: "copy"                    # copy | move | write
  auto_classify: true
```

---

## 技术栈

| 层级 | 选型 |
|------|------|
| 运行时 | Python 3.11+ |
| 向量数据库 | ChromaDB (本地) |
| 嵌入模型 | bge-m3 (Dense + Sparse + ColBERT) |
| LLM | Ollama (本地) + MiniMax (远程回退) |
| 文件监控 | watchdog |
| 配置 | Pydantic + YAML |
| 日志 | loguru |
| CLI | Typer |

---

## 许可证

MIT
