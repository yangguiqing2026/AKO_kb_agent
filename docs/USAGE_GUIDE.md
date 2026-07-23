# OAK Agent 使用指南

> 完整的操作手册，从安装到高级用法

---

## 目录

1. [环境准备](#1-环境准备)
2. [安装部署](#2-安装部署)
3. [基础用法](#3-基础用法)
4. [配置详解](#4-配置详解)
5. [三大引擎](#5-三大引擎)
6. [自动管线与分类归档](#6-自动管线与分类归档)
7. [三向量检索](#7-三向量检索)
8. [与 Obsidian 集成](#8-与-obsidian-集成)
9. [与 AKO_knowledge 集成](#9-与-ako_knowledge-集成)
10. [提示词系统](#10-提示词系统)
11. [CLI 命令参考](#11-cli-命令参考)
12. [常见问题](#12-常见问题)

---

## 1. 环境准备

### 系统要求

- Python 3.11+
- Ollama（本地 LLM）
- 可选：FlagEmbedding（完整三向量支持）

### 安装 Ollama

从 https://ollama.com 下载并安装 Ollama，然后拉取所需模型：

```bash
# 嵌入模型（三向量）
ollama pull bge-m3

# LLM 模型
ollama pull qwen2.5:7b
```

### 可选：安装 FlagEmbedding

完整三向量支持需要 FlagEmbedding 库：

```bash
pip install FlagEmbedding
```

模型路径（自动检测）：
- `C:/Users/Yangyuehao/.cache/modelscope/BAAI/bge-m3`
- 或 `BAAI/bge-m3`（HuggingFace 自动下载）

---

## 2. 安装部署

### 使用 Poetry（推荐）

```bash
cd D:\AKO_kb_agent
poetry install
```

### 使用 pip

```bash
cd D:\AKO_kb_agent
pip install -e .
```

### 验证安装

```bash
oak --help
```

---

## 3. 基础用法

### 3.1 初始化 Vault

```bash
# 使用默认路径 (D:/AKO_knowledge)
oak init

# 指定路径
oak init --path D:/MyVault
```

初始化后会创建以下目录结构：

```
D:/AKO_knowledge/
├── Inbox/              # 摄入暂存区
├── Sources/            # 按来源分类
│   ├── Web/
│   ├── Email/
│   └── Local/
├── Digest/             # 消化后的知识单元
│   ├── Articles/
│   ├── Papers/
│   ├── Notes/
│   └── Meetings/
├── MOCs/               # 自动生成的专题图
├── Projects/           # 项目空间
├── Daily/              # 每日笔记
├── Templates/          # 模板库
├── Attachments/        # 附件
└── .oak/               # 系统文件
    ├── embeddings/
    └── logs/
```

### 3.2 摄入文件

```bash
# 摄入单个文件
oak ingest D:/Downloads/笔记.md

# 摄入整个目录
oak ingest D:/Downloads/待整理

# 输出示例
# 已摄入: Python 编程笔记 (id=doc-a1b2c3d4e5f6)
```

摄入后的文件会被复制到 `Inbox/` 目录，文件名格式为 `YYYY-MM-DD_HHMMSS_<hash>.md`。

### 3.3 查看状态

```bash
oak status
```

输出示例：

```
=== OAK Agent 状态 ===
Vault 路径: D:/AKO_knowledge
Ollama: http://localhost:11434 (qwen2.5:7b)
嵌入模型: bge-m3
发酵调度: 每日 0 2 * * *

--- Vault 统计 ---
  inbox: 12
  digest: 45
  mocs: 3
  projects: 2
  daily: 28
```

### 3.4 启动后台服务

```bash
oak daemon
```

后台服务会：
1. 监控配置的目录，自动摄入新文件
2. 监听配置文件变更，热加载配置
3. 按 `Ctrl+C` 停止

---

## 4. 配置详解

编辑项目根目录的 `.oakrc.yaml`：

### 全局配置

```yaml
oak:
  version: "0.1.0"
  vault_path: "D:/AKO_knowledge"    # Vault 根目录
```

### 摄入配置

```yaml
ingestion:
  monitor_paths:                     # 监控目录列表
    - "D:/Downloads/待整理"
    - "D:/BaiduSyncdisk/工作文档"
  file_extensions: [".md", ".txt", ".pdf", ".docx", ".html"]
  inbox_ttl_days: 7                  # Inbox 保留天数
```

### 消化配置

```yaml
digestion:
  embedding_model: "bge-m3"          # 嵌入模型
  chunk_size: 512                    # 分块大小（字符）
  chunk_overlap: 50                  # 块间重叠
  llm_endpoint: "http://localhost:11434"
  llm_model: "qwen2.5:7b"           # 本地 LLM
  fallback_llm:                      # 远程回退
    provider: "minimax"
    model: "abab6.5s-chat"
    api_key: "your-api-key"
    base_url: "https://api.minimax.chat/v1"
```

### 发酵配置

```yaml
fermentation:
  daily_schedule: "0 2 * * *"        # 每日 02:00
  weekly_schedule: "0 4 * * 0"       # 每周日 04:00
  similarity_threshold: 0.72         # 关联建议阈值
  min_cluster_size: 3                # MOC 最小聚类数
  auto_link: true                    # 自动写入双向链接
```

### 环境变量覆盖

所有配置项都可通过 `OAK_` 前缀的环境变量覆盖：

```bash
export OAK_VAULT_PATH="D:/AnotherVault"
export OAK_OLLAMA_MODEL="qwen2.5:14b"
```

---

## 5. 三大引擎

### 5.1 摄入引擎 (Ingestion Engine)

**职责：** 将散落内容统一摄入到 Inbox，不做判断。

**工作流程：**

```
源文件 → 读取内容 → 计算哈希 → 去重检查 → 生成目标文件名 → 写入 Inbox
```

**支持的文件格式：** `.md`, `.txt`, `.pdf`, `.docx`, `.html`

**去重机制：** 基于内容 SHA-256 哈希，相同内容的文件不会重复摄入。

**文件监控：** `oak daemon` 启动后，自动监控 `monitor_paths` 中的目录，检测到新文件立即摄入。

### 5.2 消化引擎 (Digestion Engine)

**职责：** 将 Inbox 中的原始文档分解为结构化知识单元。

**处理管线：**

```
原始文档
  ↓
Frontmatter 解析 → 正文提取 → 文本清洗
  ↓
三向量嵌入 (bge-m3: Dense + Sparse + ColBERT)
  ↓
LLM 摘要生成 + 实体提取
  ↓
标签推断 (三层):
  1. Rule-based: 关键词匹配
  2. Embedding: 向量相似度
  3. LLM: 仲裁冲突
  ↓
分块 (Chunking)
  ↓
存入 ChromaDB (含三向量 metadata)
  ↓
更新实体图谱 (EntityGraph)
```

**标签体系：**

| 维度 | 标签 | 示例 |
|------|------|------|
| type | 内容类型 | article, paper, note, meeting, idea, reference |
| domain | 领域 | tech, biz, design, research, personal, project |
| status | 处理状态 | raw, digested, fermented, distilled, archived |
| priority | 重要度 | P0, P1, P2, P3 |
| source | 来源 | web, local, email, clip, manual |

### 5.3 发酵引擎 (Fermentation Engine)

**职责：** 让知识自行产生连接。

**发酵周期：**

| 周期 | 触发条件 | 动作 |
|------|----------|------|
| 微发酵 | 新文档入库 | 即时相似度检索 → 生成关联建议 |
| 日发酵 | 每日 02:00 | 昨日新文档聚类 → 生成/更新 MOC |
| 周发酵 | 每周日 04:00 | 全库主题漂移检测 → 蒸馏报告 |
| 月发酵 | 每月 1 日 | 全库图谱重构 → 可视化 |

**关联发现维度：**
1. **向量邻居** — 余弦相似度 Top-K
2. **实体共现** — 共享实体的文档对
3. **语义桥接** — LLM 判断跨领域概念连接

**发酵评分公式：**

```
Score = 连接密度 × 0.4 + 时效权重 × 0.3 + 交互权重 × 0.2 + 质量权重 × 0.1
```

---

## 6. 自动管线与分类归档

### 6.1 自动处理管线

完整管线：**扫描 → 摄入 → LLM 消化 → 写入 Vault → 入知识库 → 分类归档**

```bash
# 扫描目录并完整处理
oak scan D:/Documents

# 多目录扫描
oak scan D:/Documents D:/Downloads/资料

# 仅扫描不处理（dry run）
oak scan D:/Documents --dry-run

# 定时循环扫描（每小时）
oak pipeline D:/Documents --interval 3600
```

也可使用独立脚本：

```bash
python scripts/auto_pipeline.py --scan D:/Documents
python scripts/auto_pipeline.py --scan D:/Documents --loop --interval 1800
```

### 6.2 文件分类归档

消化后的文件会根据 LLM 提取的领域标签自动分类到 `D:\AG_docs` 下的子目录。

**目录结构：**

```
D:\AG_docs\
├── 技术\            ← domain/tech
│   ├── 文章\        ← type/article
│   ├── 论文\        ← type/paper
│   └── 笔记\        ← type/note
├── 商业\            ← domain/biz
├── 设计\            ← domain/design
├── 研究\            ← domain/research
├── 项目\            ← domain/project
├── 个人\            ← domain/personal
└── 未分类\          ← 无法确定领域
```

**使用方式：**

```bash
# 快速分类（仅规则匹配，不用 LLM，速度快）
oak organize D:/Documents --quick

# 完整分类（LLM 分析 + 归档，质量高）
oak organize D:/Documents

# 移动模式（不保留原文件）
oak organize D:/Documents --mode move

# 不递归子目录
oak organize D:/Documents --no-recursive
```

**分类逻辑：**

| 模式 | 方式 | 速度 | 质量 |
|------|------|------|------|
| `--quick` | 文件名/路径关键词规则匹配 | 极快 | 一般 |
| 完整模式 | LLM 提取 domain 标签 → 映射目录 | 较慢 | 高 |

**归档模式：**

| 模式 | 说明 |
|------|------|
| `copy` | 复制文件到目标目录（默认） |
| `move` | 移动文件（原文件删除） |
| `write` | 写入处理后的 Markdown（含 Frontmatter） |

### 6.3 配置

```yaml
organizer:
  docs_path: "D:/AG_docs"        # 归档根目录
  mode: "copy"                    # copy | move | write
  auto_classify: true             # 是否自动分类
```

---

## 7. 三向量检索

OAK Agent 使用 **bge-m3** 三向量混合检索，与 `D:\AKO_knowledge` 完全兼容。

### 三向量组成

| 向量类型 | 维度 | 用途 |
|----------|------|------|
| Dense | 1024-dim | 语义理解，ANN 检索 |
| Sparse | 变长词表 | 关键词精确匹配 |
| ColBERT | 多 token 向量 | 细粒度 token 级交互 |

### 入库流程

```
文档 → bge-m3 encode → Dense(1024d) → ChromaDB embedding
                      → Sparse(lexicon) → metadata.sparse_lexicon (JSON)
                      → ColBERT(multi-vec) → metadata.colbert_tokens (JSON)
```

### 检索流程

可复用 `D:\AKO_knowledge` 的 `HybridRetriever`：

```python
from hybrid_retrieval import HybridRetriever
import chromadb

client = chromadb.PersistentClient(path="D:/AKO_knowledge/chroma_db")
collection = client.get_collection("ako_photos")

retriever = HybridRetriever(
    collection=collection,
    embedding_model="bge-m3",
)

results = retriever.search("陶粒墙板结构设计", top_k=5)
```

### FlagEmbedding vs Ollama

| 模式 | Dense | Sparse | ColBERT | 检索质量 |
|------|-------|--------|---------|----------|
| FlagEmbedding | ✓ | ✓ | ✓ | 最高 |
| Ollama 降级 | ✓ | 本地构建 | 本地构建 | 良好 |

---

## 8. 与 Obsidian 集成

### 兼容性保证

- **Frontmatter** — 标准 YAML，Obsidian 原生解析
- **双向链接** — `[[文件名]]` 格式，不含扩展名
- **标签** — `#标签名` 格式
- **文件名** — 自动替换特殊字符 `\/:*?"<>|`
- **MOC 文件** — 包含 `MOC` 标签，便于 Obsidian 查询

### 推荐工作流

1. 在 Obsidian 中打开 `D:/AKO_knowledge` 作为 Vault
2. 运行 `oak daemon` 后台监控
3. 将文件丢入监控目录，OAK 自动摄入、消化、归档
4. 在 Obsidian 中查看自动生成的 MOC 和双向链接

---

## 9. 与 AKO_knowledge 集成

OAK Agent 的向量数据与 `D:\AKO_knowledge` 共享同一个 ChromaDB 实例和 metadata 格式。

### 共享数据

- ChromaDB 路径：`D:/AKO_knowledge/chroma_db`
- Collection：`ako_photos`（或配置的新 collection）
- Metadata 格式：`sparse_lexicon` + `colbert_tokens` (JSON)

### 双写支持

OAK Agent 消化的文档会写入同一个 ChromaDB，可被 `D:\AKO_knowledge` 的 `knowledge_service.py` API 直接检索。

---

## 10. 提示词系统

所有 LLM 提示词以 YAML 文件存储在 `oak/prompts/` 目录，支持热加载。

### 可用提示词

| 文件 | 用途 | temperature |
|------|------|-------------|
| `summarize_document.yaml` | 文档摘要生成 | 0.3 |
| `infer_tags.yaml` | 标签推断 | 0.2 |
| `discover_links.yaml` | 关联发现 | 0.4 |
| `generate_moc.yaml` | MOC 生成 | 0.3 |
| `distill_knowledge.yaml` | 知识蒸馏 | 0.2 |

### 自定义提示词

在 `oak/prompts/` 下创建新的 YAML 文件：

```yaml
name: my_custom_prompt
system: |
  你是一个...
user: |
  请处理以下内容：
  {content}
temperature: 0.3
max_tokens: 512
```

修改后无需重启，`PromptRegistry` 会自动检测变更。

---

## 11. CLI 命令参考

```bash
# 初始化 Vault
oak init [--path PATH] [--config CONFIG]

# 摄入文件/目录
oak ingest SOURCE [--config CONFIG]

# 触发消化
oak digest [--inbox] [--config CONFIG]

# 触发发酵
oak ferment [--depth micro|daily|weekly|monthly] [--config CONFIG]

# 查看状态
oak status [--config CONFIG]

# 扫描 → 分析 → 写入 Obsidian → 入知识库 → 分类归档
oak scan PATHS... [--dry-run] [--recursive] [--config CONFIG]

# 文件分类归档到 D:\AG_docs
oak organize PATHS... [--quick] [--mode copy|move|write] [--config CONFIG]

# 启动自动管线（定时扫描）
oak pipeline PATHS... [--interval 3600] [--once] [--config CONFIG]

# 启动后台服务
oak daemon [--config CONFIG]

# 查看帮助
oak --help
```

---

## 12. 常见问题

### Q: Ollama 连接失败怎么办？

A: OAK 会自动回退到 MiniMax 远程 API。确保 `.oakrc.yaml` 中配置了有效的 API Key。

### Q: 如何切换嵌入模型？

A: 修改 `.oakrc.yaml` 中的 `digestion.embedding_model`，支持 `bge-m3` 和 `nomic-embed-text`。

### Q: 摄入的文件在哪里？

A: 所有摄入的文件存储在 `D:/AKO_knowledge/Inbox/` 目录，消化后移动到 `Digest/` 子目录。

### Q: 如何查看发酵评分？

A: 每篇文档的 `fermentation_score` 存储在 Frontmatter 中，可在 Obsidian 中直接查看。

### Q: 支持哪些编程语言？

A: OAK Agent 使用 Python 3.11+ 开发，目前仅支持 Python。

---

## 性能约束

| 指标 | 约束 |
|------|------|
| 单文件摄入 | < 100ms |
| 单文件消化 (LLM) | < 5s |
| 批量消化并发 | ≤ 4 线程 |
| 向量检索 | < 200ms |
| 内存占用 | < 1GB |
| 日志保留 | 30 天 |

---

*文档版本 v0.1 — OAK Agent*
