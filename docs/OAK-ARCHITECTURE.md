# OAK Agent — 架构白皮书 v0.1

> **Obsidian Auto-Knowledge Agent**  
> 基于 Karpathy "压缩即智能" 哲学的自主知识发酵系统  
> 文档编号：OAK-ARCH-001  |  状态：P0 基座设计  

---

## 1. 设计哲学

### 1.1 核心隐喻：知识发酵

将知识库视为一个**活的发酵罐**（Fermentation Vat），而非静态仓库：

- **摄入（Ingestion）** → 原料投放，不做判断，先存后理
- **消化（Digestion）** → 酶解提取，将原料分解为结构化信息单元
- **发酵（Fermentation）** → 关联产生，在无监督状态下让概念自行碰撞、连接、结晶
- **蒸馏（Distillation）** → 知识提纯，周期性将松散关联压缩为高密度知识晶体（MOC / 专题笔记）

### 1.2 Karpathy 原则映射

| 原则 | OAK 实现 |
|------|----------|
| 压缩即智能 | 周期性笔记聚合 → 专题蒸馏（MOC 自动生成） |
| 梯度下降 = 学习 | 标签权重随使用频率动态调整，热点上浮 |
| 注意力机制 | 基于时效性、关联强度、用户行为的动态召回 |
| 涌现 | 跨文档概念关联，非预设的 "Serendipity Links" |

---

## 2. 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                         OAK Agent                            │
├─────────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐  │
│  │  Ingestion  │  │  Digestion  │  │   Fermentation      │  │
│  │   Engine    │→ │   Engine    │→ │     Engine          │  │
│  │  (摄入)     │  │  (消化)     │  │    (发酵)           │  │
│  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘  │
│         │                │                    │             │
│         ▼                ▼                    ▼             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              Knowledge State Graph                   │   │
│  │         (ChromaDB / Qdrant 向量层 + 图关系层)         │   │
│  └─────────────────────────────────────────────────────┘   │
│                            │                                │
│                            ▼                                │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              Vault Manager                            │   │
│  │    (Obsidian 兼容文件系统 + 模板引擎 + 双链维护)        │   │
│  └─────────────────────────────────────────────────────┘   │
│                            │                                │
│                            ▼                                │
│  ┌─────────────────────────────────────────────────────┐   │
│  │              Scheduler / Event Loop                   │   │
│  │         (APScheduler + Watchdog + Cron)               │   │
│  └─────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────┘
```

### 2.1 模块职责矩阵

| 模块 | 职责 | 输出物 | 频率 |
|------|------|--------|------|
| **Ingestion Engine** | 监控文件变动、爬取网页剪藏、接收邮件/消息投递 | 原始文档 + 提取文本 + 元数据 | 事件驱动 |
| **Digestion Engine** | 实体提取、摘要生成、标签推断、分类归档 | 结构化元数据 + 推荐标签 + 知识单元 | 实时/准实时 |
| **Fermentation Engine** | 关联发现、MOC 生成、知识图谱更新、发酵报告 | 双向链接建议 + 新 MOC 文件 + 图谱增量 | 定时触发 |
| **Vault Manager** | 目录维护、模板渲染、文件名规范化、冲突解决 | Obsidian 兼容 Markdown 文件树 | 事件驱动 |
| **Scheduler** | 周期发酵、定时整理、心跳监控、任务队列 | 执行日志 + 状态快照 | 常驻 |

---

## 3. 数据流设计

### 3.1 主循环：FERMENTATION_CYCLE

```
[原始输入] → INGEST → PARSE → EXTRACT → EMBED → STORE
                                              ↓
[发酵触发] → RETRIEVE → CLUSTER → CONNECT → DISTILL → WRITE
                                              ↓
[反馈闭环] → TRACK → SCORE → RETRAIN(Tag权重) → 下一轮
```

### 3.2 状态机（LangGraph 风格）

```python
class FermentationState(TypedDict):
    documents: List[Document]      # 待处理文档队列
    embeddings: List[Vector]       # 向量表示
    entities: List[Entity]         # 提取实体
    relations: List[Relation]      # 推断关系
    suggestions: List[Link]        # 连接建议
    mocs: List[MOC]                # 生成的专题图
    log: List[LogEntry]            # 执行日志
```

State Transitions:
```
IDLE → INGESTION → (new_docs) → DIGESTION → (embedded) → FERMENTATION
                                                        ↓
                              IDLE ←─────────── COMPLETED ← (mocs_written)
```

---

## 4. 核心引擎详解

### 4.1 Ingestion Engine（摄入引擎）

**功能：** 将散落内容统一摄入到 **Inbox** 暂存区，不做判断。

**输入源：**

| 源类型 | 协议/方式 | 配置项 |
|--------|-----------|--------|
| 本地文件监控 | `watchdog` | `MONITOR_PATHS` |
| 浏览器剪藏 | WebExtension / HTTP API | `CLIP_ENDPOINT` |
| 邮件投递 | IMAP / SMTP | `EMAIL_POLL_INTERVAL` |
| 手动投递 | 文件拷贝 / CLI | `INBOX_PATH` |
| 外部 API | RSS / Webhook | `WEBHOOK_URLS` |

**输出：** `YYYY-MM-DD_HHMMSS_<fingerprint>.md` 放入 `Inbox/`  
**元数据：** 原始路径、来源类型、摄入时间、内容哈希

### 4.2 Digestion Engine（消化引擎）

**功能：** 将 Inbox 中的原始文档分解为结构化知识单元。

**处理管线：**

```
Raw Markdown → Frontmatter解析 → 正文提取 → 分块(Chunking)
                                               ↓
                                    [LLM 调用] → 摘要(Summary) + 实体(Entities) + 关键词(Keywords) + 标签(Tags)
                                               ↓
                                    [Embedding] → nomic-embed-text / bge-m3 → 向量入库
                                               ↓
                                    [分类] → 基于规则 + 向量相似度 → 目标目录
```

**标签体系（Tag Taxonomy）：**

采用 **4 层标签** 统一格式化：

```yaml
tags:
  - #type/{article|paper|note|meeting|idea|reference}      # 内容类型
  - #domain/{tech|biz|design|research|personal|project}   # 领域
  - #status/{raw|digested|fermented|distilled|archived}    # 处理状态
  - #priority/{P0|P1|P2|P3}                                # 重要度（由内容推断）
  - #source/{web|local|email|clip|manual}                  # 来源
```

**标签推断规则：**

1. **Rule-based 层**（优先）：文件名关键词、路径关键词、正则匹配
2. **Embedding 层**（兜底）：与已知标签向量比对，Top-3 相似标签
3. **LLM 层**（仲裁）：当 Rule + Embedding 冲突时，LLM 裁决

### 4.3 Fermentation Engine（发酵引擎）

**核心功能：让知识自行产生连接。**

#### 4.3.1 关联发现（Serendipity Link）

```python
# 伪代码
for doc in recent_docs:
    # 1. 向量邻居检索
    neighbors = vector_db.similarity_search(doc.embedding, k=5)
    
    # 2. 实体共现检测
    shared_entities = entity_graph.get_shared_entities(doc, neighbors)
    
    # 3. 语义桥接（跨领域但语义相关）
    semantic_bridge = llm.detect_bridge(doc, neighbors)
    
    if shared_entities or semantic_bridge:
        suggest_link(doc, neighbor, reason=bridge_reason)
```

#### 4.3.2 发酵周期（Fermentation Cycle）

| 周期 | 触发条件 | 动作 |
|------|----------|------|
| **微发酵** | 新文档入库 | 即时相似度检索 → 生成 3-5 个关联建议 |
| **日发酵** | 每日 02:00 | 昨日所有新文档聚类 → 生成/更新 MOC |
| **周发酵** | 每周日 04:00 | 全库主题漂移检测 → 生成专题蒸馏报告 |
| **月发酵** | 每月 1 日 | 全库知识图谱重构 → 生成图谱可视化 |

#### 4.3.3 MOC 自动生成

**MOC（Map of Content）** 是发酵的结晶物：

```markdown
---
tags: [MOC, auto-generated]
date: 2026-06-20
fermentation_id: fc-20260620-001
---

# MOC: 陶粒墙板技术方案

> 自动聚合了 7 篇相关笔记，最后更新于 2026-06-20

## 核心节点
- [[陶粒墙板结构设计]]
- [[LC25 混凝土配比]]
- [[阿格样板房验收标准]]

## 关联发现
- [[蒲公英组网]] → 远程协作测试环境
- [[nomic-embed-text]] → 知识库嵌入模型选型

## 待发酵（孤立节点）
- [[建筑废弃物再生]]（仅出现 1 次，等待更多关联）

---
*本 MOC 由 OAK Fermentation Engine 自动生成，可人工修订。*
```

---

## 5. Vault 目录结构

```
OAK_Vault/
├── .oak/                          # OAK 系统文件（用户不可见）
│   ├── config.yaml                # 配置文件
│   ├── state.db                   # SQLite 状态库
│   ├── embeddings/                # 向量缓存
│   └── logs/                    # 运行日志
│
├── Inbox/                         # 暂存区（原始文档）
│   ├── 2026-06-20_143022_a7f3d.md
│   └── ...
│
├── Sources/                       # 按来源组织
│   ├── Web/
│   ├── Email/
│   └── Local/
│
├── Digest/                        # 消化后的知识单元
│   ├── Articles/                  # 文章类
│   ├── Papers/                    # 论文类
│   ├── Notes/                     # 笔记类
│   └── Meetings/                  # 会议类
│
├── MOCs/                          # 自动生成的专题图
│   ├── auto-陶粒墙板技术方案.md
│   ├── auto-AKO_Hub架构.md
│   └── ...
│
├── Projects/                      # 项目空间（手动/半自动）
│   ├── 陶粒墙板P0/
│   └── 阿格样板房/
│
├── Daily/                         # 日志流
│   └── 2026-06-20.md
│
├── Templates/                     # 模板库
│   ├── article.md
│   ├── meeting.md
│   └── moc.md
│
└── Attachments/                   # 附件/图片
```

---

## 6. 技术栈

| 层级 | 选型 | 理由 |
|------|------|------|
| 运行时 | Python 3.11+ | 生态丰富，Ollama 兼容 |
| 向量数据库 | ChromaDB（本地）/ Qdrant（高级） | 用户已有 ChromaDB 经验 |
| 嵌入模型 | nomic-embed-text | 用户已部署，轻量高效 |
| LLM 路由 | Ollama（本地）+ Kimi API（远程） | 符合用户网络环境 |
| 文件监控 | watchdog | 跨平台，稳定 |
| 调度 | APScheduler | 任务调度，支持 cron |
| 配置 | Pydantic + YAML | 类型安全，易维护 |
| 日志 | loguru | 结构化日志 |
| 前端（可选） | Streamlit / Gradio | 管理面板，快速迭代 |

---

## 7. 配置接口设计

```yaml
# .oak/config.yaml
oak:
  version: "0.1.0"
  vault_path: "D:/Obsidian/OAK_Vault"
  
ingestion:
  monitor_paths:
    - "D:/Downloads/待整理"
    - "D:/BaiduSyncdisk/工作文档"
  file_extensions: [".md", ".txt", ".pdf", ".docx", ".html"]
  inbox_ttl_days: 7                    # Inbox 保留天数，超期自动归档

digestion:
  embedding_model: "nomic-embed-text"
  chunk_size: 512
  chunk_overlap: 50
  llm_endpoint: "http://localhost:11434"  # Ollama
  llm_model: "qwen2.5:7b"               # 本地模型选型
  fallback_llm:                         # 远程兜底
    provider: "kimi"
    model: "moonshot-v1-8k"

fermentation:
  daily_schedule: "0 2 * * *"          # 每日 02:00
  weekly_schedule: "0 4 * * 0"         # 每周日 04:00
  similarity_threshold: 0.72           # 关联建议阈值
  min_cluster_size: 3                  # MOC 生成最小聚类数
  auto_link: true                      # 是否自动写入双向链接

vault:
  tag_taxonomy: [type, domain, status, priority, source]
  template_engine: "jinja2"
  daily_note_format: "YYYY-MM-DD"
  
logging:
  level: "INFO"
  retention: "30 days"
```

---

## 8. 关键算法：FermentationScore

用于评估一篇笔记的"发酵成熟度"，决定是否触发蒸馏：

```python
class FermentationScore:
    """
    发酵评分 = 连接密度 × 时效权重 × 交互权重 × 质量权重
    """
    def compute(self, doc) -> float:
        link_density = len(doc.outgoing_links) + len(doc.incoming_links)
        recency = exp(-days_since_modified / 30)  # 30 天衰减
        access_score = log(1 + doc.access_count)
        quality = doc.content_length / 1000  # 千字为单位
        
        return link_density * 0.4 + recency * 0.3 + access_score * 0.2 + quality * 0.1
```

---

## 9. 交付路线图

| 阶段 | 目标 | 里程碑 |
|------|------|--------|
| **P0** | 基座：Ingestion + Digestion + Vault Manager | 能自动摄入、打标签、归档 |
| **P1** | 发酵：Fermentation Engine + MOC 自动生成 | 能发现关联、生成 MOC |
| **P2** | 智能：自适应标签 + 用户反馈学习 | 标签准确率 > 85% |
| **P3** | 生态：浏览器插件 + 移动端投递 | 全端覆盖 |

---

## 10. 与现有系统（AKO_Hub）的接口

```
AKO_Hub                          OAK Agent
   │                                  │
   │  KnowledgeHub 查询接口            │
   │←────────────────────────────────→│  双向：OAK 蒸馏后的高密度知识
   │                                  │       回流到 AKO KnowledgeHub
   │  TaskHub 任务触发                 │
   │←────────────────────────────────→│  OAK 发酵发现的新项目线索
   │                                  │       可生成 AKO 任务卡片
```

---

*文档结束 — 交付 Qoder 进行代码实现*
