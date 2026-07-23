# AKO_kb_agent (OAK Agent) — 功能列表 v0.1.0

> Obsidian Auto-Knowledge Agent  
> 基于 Karpathy "压缩即智能" 哲学的自主知识发酵系统

---

## 一、三大核心引擎

### 1. 摄入引擎 (Ingestion Engine)
- 自动将散落文件统一摄入到 **Inbox** 暂存区
- 支持单文件摄入和批量目录摄入
- 基于内容 **SHA-256 哈希去重**，相同文件不重复摄入
- 自动解析 Frontmatter，提取元数据
- 文件名格式：`YYYY-MM-DD_HHMMSS_<fingerprint>.md`

### 2. 消化引擎 (Digestion Engine)
- LLM 驱动的**摘要生成**、**实体提取**、**关键词提取**
- **三层标签推断策略**：
  - Rule-based（文件名/路径关键词匹配）
  - Embedding（向量相似度比对）
  - LLM（冲突仲裁）
- **4层标签体系**：type / domain / status / priority / source
- 文档分块 (Chunking)，chunk_size=512, overlap=50
- 向量嵌入入库 (ChromaDB)

### 3. 发酵引擎 (Fermentation Engine)
- **关联发现**：向量邻居 + 实体共现 + 语义桥接三种维度
- **MOC 自动生成**：自动聚合多篇相关笔记生成专题索引页
- **四层发酵周期**：
  - 微发酵：新文档入库即时触发
  - 日发酵：每日 02:00
  - 周发酵：每周日 04:00
  - 月发酵：每月 1 日
- **发酵评分算法**：连接密度×0.4 + 时效权重×0.3 + 交互权重×0.2 + 质量权重×0.1

---

## 二、CLI 命令

| 命令 | 功能 |
|------|------|
| `oak init --path PATH` | 初始化 Vault 目录结构 |
| `oak ingest SOURCE` | 摄入单个文件/整个目录到 Inbox |
| `oak digest --inbox` | 手动触发消化引擎 |
| `oak ferment --depth daily` | 手动触发发酵 (micro/daily/weekly/monthly) |
| `oak status` | 查看 Vault 统计信息 |
| `oak scan PATHS` | 完整管线：扫描→摄入→LLM分析→写入Vault→入知识库→分类归档 |
| `oak scan PATHS --dry-run` | 仅扫描预览，不实际处理 |
| `oak organize PATHS` | 文件自动分类归档到 `D:\AG_docs` |
| `oak organize PATHS --quick` | 快速模式，仅规则分类不用 LLM |
| `oak pipeline PATHS --interval 3600` | 定时循环扫描管线 |
| `oak pipeline PATHS --once` | 仅执行一次管线 |
| `oak daemon` | 后台常驻服务（文件监控 + 配置热加载） |

---

## 三、关键技术特性

1. **文件系统实时监控** — watchdog 监控指定目录，检测到新文件自动摄入
2. **SHA-256 去重** — 内容哈希防止重复摄入
3. **三层标签推断** — Rule → Embedding → LLM 渐进式策略
4. **三向量混合检索** — bge-m3：Dense(1024维) + Sparse(词袋) + ColBERT(多向量)
5. **LLM 双通道回退** — Ollama 本地优先，MiniMax/Kimi 远程自动切换
6. **自动分类归档** — 按 domain/type 标签自动归档到领域子目录
7. **知识图谱构建** — NetworkX 实体关系图
8. **配置文件热加载** — 修改 `.oakrc.yaml` 无需重启
9. **环境变量覆盖** — 所有配置支持 `OAK_` 前缀环境变量
10. **结构化日志** — loguru，保留 30 天

---

## 四、Obsidian 兼容输出

- 标准 YAML Frontmatter
- `[[双向链接]]` 格式
- `#标签` 格式
- Jinja2 模板：article / meeting / MOC
- Vault 目录：Inbox / Sources / Digest(Articles,Papers,Notes,Meetings) / MOCs / Projects / Daily / Templates / Attachments

---

## 五、LLM 提示词系统

| 提示词文件 | 用途 |
|-----------|------|
| `summarize_document.yaml` | 文档摘要生成 |
| `infer_tags.yaml` | 标签推断 |
| `discover_links.yaml` | 关联发现 |
| `generate_moc.yaml` | MOC 专题图生成 |
| `distill_knowledge.yaml` | 知识蒸馏 |

支持热加载，可在 `oak/prompts/` 下自定义添加。

---

## 六、支持的文件格式

`.md` `.txt` `.pdf` `.docx` `.html` `.pptx`

---

## 七、技术栈

| 组件 | 选型 |
|------|------|
| 语言 | Python 3.11+ |
| 向量数据库 | ChromaDB |
| 嵌入模型 | bge-m3（三向量） |
| LLM | Ollama (qwen2.5:7b) / MiniMax / Kimi |
| 文件监控 | watchdog |
| 定时调度 | APScheduler |
| 知识图谱 | NetworkX |
| CLI | Typer |
| 配置 | Pydantic + YAML |
| 日志 | loguru |
| 模板 | Jinja2 |
| 包管理 | Poetry |

---

## 八、交付阶段

- **P0（已完成）**：自动摄入 + 标签推断 + 向量入库 + LLM双通道回退 + 自动分类归档
- **P1（已完成）**：月发酵报告 + APScheduler 定时发酵 + 微发酵管线集成 + CLI 发酵命令 + 发酵报告写入
- **P2（已完成）**：标签权重动态调整 + 用户反馈学习 + 标签准确率统计 (TagAccuracyTracker)
- **P3（已完成）**：浏览器剪藏 API + 移动端投递 Webhook

---

## 九、P1 新增功能

### 1. 月发酵报告 (Monthly Fermentation)
- 全库知识图谱重构统计
- 领域集群分布（doc_count + avg_score）
- 热点文档识别（高连接度 Top 10）
- 知识孤岛发现（高分但零连接）
- 报告写入 `MOCs/auto-fermentation-monthly-YYYYMMDD.md`

### 2. 定时发酵 (APScheduler)
- daemon 启动时自动注册日/周/月定时任务
- 日发酵：每日 02:00 自动生成 MOC
- 周发酵：每周日 04:00 生成蒸馏报告
- 月发酵：每月 1 日 04:00 生成图谱报告
- 配置兼容 `.oakrc.yaml` 的 cron 表达式

### 3. 微发酵管线集成
- `oak scan` 处理完每个文档后自动触发微发酵
- 关联建议自动写入文档 outgoing_links

### 4. CLI 发酵命令
- `oak ferment --depth micro --doc-id xxx` 对单文档即时关联检索
- `oak ferment --depth daily` 日发酵生成 MOC
- `oak ferment --depth weekly` 周发酵写报告
- `oak ferment --depth monthly` 月发酵写图谱报告

---

## 十、P2 新增功能

### 1. 标签权重动态调整
- `Tag.usage_count` + `Tag.last_used` 追踪标签使用频率
- 高使用率标签自动提升排序权重

### 2. 用户反馈学习 (TagFeedback)
- `TagFeedback` 模型支持 accept/reject/modify 三种反馈
- 记录 doc_id、tag、action、suggested_tag

### 3. 标签准确率统计 (TagAccuracyTracker)
- 按来源 (rule/embedding/llm/manual) 追踪准确率
- 按类别 (type/domain/status/priority/source) 追踪准确率
- `get_low_accuracy_sources()` 自动识别低准确率来源
- `get_report()` 生成完整准确率报告

---

## 十一、P3 新增功能

### 1. 浏览器剪藏 API
- `POST /api/clip` 接收浏览器扩展剪藏内容
- 支持 url、title、content、metadata
- 自动构建 Markdown → 摄入 Inbox

### 2. 移动端投递 Webhook
- `POST /api/webhook` 接收移动端文本投递
- 支持 JSON 文本模式 + multipart 文件上传
- 记录来源 app (drafts/obsidian-mobile 等)

### 3. 管理 API
- `GET /api/health` 健康检查
- `GET /api/status` Vault 统计查询
- `GET /api/ping` 连通性测试

### 4. 启动方式
- `python -m oak.core.api --port 8765`
- 配置 `aiohttp` 运行服务器

---

*文档由项目分析自动生成，2026-07-21*
