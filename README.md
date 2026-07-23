---
ako_doc_id: AKO_README_KB_001
ako_version: v0.1.0
ako_status: 草稿
ako_title: 知识库 Agent (KB)
ako_category: Agent
ako_author: 杨越浩
ako_created: 2026-07-14
ako_source: AKO_DOC_001 v1.0.0
ako_project_root: D:\AKO_kb_agent
---

# 知识库 Agent（KB）

## 1. 结论前置

AKO_kb_agent（KB / OAK Agent）是基于 Karpathy "压缩即智能" 哲学构建的自主知识发酵系统。它将知识库视为活的发酵罐，通过摄入（Ingestion）→ 消化（Digestion）→ 发酵（Fermentation）三阶段流水线，自动将散落的 Markdown 文档转化为高密度、强关联的知识晶体（MOC）。当前完成 P0 基座阶段，已具备自动摄入、标签推断、向量入库、LLM 双通道回退和自动分类归档能力。

## 2. 修订记录

| 版本 | 日期 | 修订人 | 修订内容 | 签发人 |
|------|------|--------|----------|--------|
| v0.1.0 | 2026-07-14 | 杨越浩 | 按 AKO_DOC_001 初始化 | （待签发） |

## 3. 项目概述

### 3.1 定位

AKO 体系的知识管理"中枢"— 自动将散落信息摄入、结构化、建立关联，输出 Obsidian 兼容的高密度知识图谱。

### 3.2 核心能力

- **自动摄入**：监控指定目录，新文件自动入库至 Inbox 暂存区，内容哈希去重
- **智能消化**：LLM 驱动的摘要生成、实体提取、标签推断（Rule → Embedding → LLM 三层策略）
- **知识发酵**：关联发现（向量邻居 + 实体共现 + 语义桥接）、MOC 自动生成、知识蒸馏
- **自动分类归档**：根据 LLM 分析结果，自动将文件分类移动到指定领域文件夹
- **bge-m3 三向量混合检索**：Dense + Sparse + ColBERT，兼容 AKO_knowledge 知识库
- **LLM 双通道回退**：Ollama 本地优先，MiniMax/Kimi 远程自动回退
- **Obsidian 兼容**：标准 YAML Frontmatter、`[[双向链接]]`、`#标签` 格式输出

### 3.3 技术栈

- Python 3.11+
- ChromaDB（本地向量数据库）
- bge-m3（三向量嵌入模型：Dense + Sparse + ColBERT）
- Ollama（本地 LLM）+ MiniMax / Kimi API（远程回退）
- watchdog（文件系统监控）
- APScheduler（定时发酵任务）
- NetworkX（知识图谱构建）
- Pydantic + Typer（配置与 CLI）
- loguru（结构化日志）

## 4. 快速开始

### 4.1 环境要求

- Python 3.11+
- Ollama 运行中
- 8 GB+ 可用内存

### 4.2 安装

```bash
# 使用 poetry
poetry install

# 或使用 pip
pip install -e .
```

安装 Ollama 模型：

```bash
# 嵌入模型（必须）
ollama pull bge-m3

# LLM 模型（推荐）
ollama pull qwen2.5:7b
```

### 4.3 运行

```bash
# 初始化 Vault
oak init --path D:/AKO_knowledge

# 摄入单个文件
oak ingest D:/Downloads/某篇笔记.md

# 扫描目录 → 分析 → 归档
oak scan D:/Documents

# 快速分类（仅规则，不用 LLM）
oak organize D:/Documents --quick

# 查看状态
oak status

# 启动后台常驻服务（自动监控文件变动）
oak daemon
```

## 5. 项目结构

```
AKO_kb_agent/
├── pyproject.toml              # Poetry 依赖管理
├── .oakrc.yaml                 # 用户配置（热加载）
├── README.md                   # 本文档
│
├── oak/                        # 主包
│   ├── cli.py                  # CLI 命令入口 (Typer)
│   ├── config.py               # Pydantic 配置模型
│   ├── state.py                # LangGraph 状态机定义
│   ├── exceptions.py           # 自定义异常体系
│   │
│   ├── core/                   # 三阶段核心引擎
│   │   ├── ingestion.py        # 摄入引擎（文件监控 → Inbox）
│   │   ├── digestion.py        # 消化引擎（实体提取、摘要、标签）
│   │   ├── fermentation.py     # 发酵引擎（关联发现、MOC 生成）
│   │   ├── pipeline.py         # 自动处理管线
│   │   ├── organizer.py        # 文件分类归档器
│   │   └── vault.py            # Vault 管理器
│   │
│   ├── models/                 # 数据模型 (Pydantic)
│   │   ├── document.py         # Document / Chunk / Entity
│   │   ├── tag.py              # Tag / TagType / Taxonomy
│   │   └── moc.py              # Map of Content 模型
│   │
│   ├── llm/                    # LLM 封装层
│   │   ├── router.py           # LLM 路由器 (Ollama → MiniMax/Kimi)
│   │   ├── ollama_client.py    # Ollama 本地调用
│   │   ├── kimi_client.py      # Kimi API 调用
│   │   ├── minimax_client.py   # MiniMax API 调用
│   │   ├── prompts.py          # 提示词注册表
│   │   └── output_parser.py    # JSON 解析 + Schema 校验
│   │
│   ├── vector/                 # 向量层
│   │   ├── embedder.py         # bge-m3 三向量嵌入
│   │   └── chroma_store.py     # ChromaDB 封装
│   │
│   ├── graph/                  # 知识图谱
│   │   └── entity_graph.py     # NetworkX 实体关系图
│   │
│   ├── utils/                  # 工具
│   │   ├── file_utils.py       # 文件操作、哈希、原子写入
│   │   ├── text_utils.py       # 文本清洗、分块
│   │   └── logging.py          # loguru 配置
│   │
│   ├── prompts/                # 提示词 YAML 模板
│   │   ├── summarize_document.yaml
│   │   ├── infer_tags.yaml
│   │   ├── discover_links.yaml
│   │   ├── generate_moc.yaml
│   │   └── distill_knowledge.yaml
│   │
│   └── templates/              # Jinja2 输出模板
│       ├── article.md.j2
│       ├── meeting.md.j2
│       └── moc.md.j2
│
├── scripts/                    # 辅助脚本
│   ├── auto_pipeline.py        # 独立自动管线
│   └── install_ollama_models.sh
│
├── tests/                      # pytest 测试
│   ├── test_ingestion.py
│   ├── test_digestion.py
│   └── test_vault.py
│
├── docs/                       # 设计文档
│   ├── OAK-ARCHITECTURE.md     # 架构白皮书
│   ├── OAK-PROMPTS.md          # 提示词设计说明
│   ├── OAK-RULES.md            # 规则引擎说明
│   └── USAGE_GUIDE.md          # 使用指南
│
└── logs/                       # 运行日志
```

## 6. 相关文档

| 文档 | 说明 |
|------|------|
| [架构白皮书](docs/OAK-ARCHITECTURE.md) | 设计哲学、系统架构、数据流、发酵算法 |
| [使用指南](docs/USAGE_GUIDE.md) | 详细操作说明 |
| [快速参考](docs/QUICK_REFERENCE.md) | 常用命令速查 |
| [提示词设计](docs/OAK-PROMPTS.md) | LLM 提示词模板说明 |
| [规则引擎](docs/OAK-RULES.md) | 标签推断规则说明 |

## 7. 术语

| 术语 | 定义 |
|------|------|
| KB / OAK | Knowledge Base Agent，知识库 Agent 代号；OAK = Obsidian Auto-Knowledge |
| 知识发酵 | 将知识库视为活的发酵罐，通过摄入→消化→发酵三阶段自动让知识产生连接的过程 |
| MOC (Map of Content) | 自动聚合多篇相关笔记生成的结构化专题索引页 |
| 三向量 | bge-m3 嵌入模型输出的 Dense（稠密）+ Sparse（稀疏词袋）+ ColBERT（多向量）三种表征 |
| Inbox | 暂存区，新文件摄入后的临时存放位置（默认保留 7 天） |
| Vault | 知识库的根目录，遵循 Obsidian 兼容目录结构 |
| 发酵周期 | 微发酵（每次入库）、日发酵（每日 02:00）、周发酵（每周日 04:00）、月发酵（每月 1 日） |
