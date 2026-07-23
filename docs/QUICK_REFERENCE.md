# OAK Agent 快速参考

> 常用命令和配置速查表

---

## 常用命令

```bash
# 初始化
oak init                                    # 默认路径 D:/AKO_knowledge
oak init --path D:/MyVault                # 指定路径

# 摄入
oak ingest file.md                          # 单文件
oak ingest D:/Downloads/待整理             # 目录

# 消化 & 发酵
oak digest --inbox                          # 消化 Inbox
oak ferment --depth daily                   # 日发酵

# 状态 & 服务
oak status                                  # 查看状态
oak daemon                                  # 后台常驻
```

---

## 关键路径

| 路径 | 用途 |
|------|------|
| `D:/AKO_knowledge` | Vault 根目录 |
| `D:/AKO_knowledge/Inbox` | 摄入暂存区 |
| `D:/AKO_knowledge/Digest` | 消化后的文档 |
| `D:/AKO_knowledge/MOCs` | 自动生成的 MOC |
| `D:/AKO_knowledge/chroma_db` | 向量数据库 |
| `.oakrc.yaml` | 配置文件 |

---

## 配置文件速查 (.oakrc.yaml)

```yaml
oak:
  vault_path: "D:/AKO_knowledge"

digestion:
  embedding_model: "bge-m3"
  llm_model: "qwen2.5:7b"
  fallback_llm:
    provider: "minimax"
    api_key: "sk-xxx"

fermentation:
  similarity_threshold: 0.72
  auto_link: true
```

---

## 标签体系

```yaml
type:     article | paper | note | meeting | idea | reference
domain:   tech | biz | design | research | personal | project
status:   raw | digested | fermented | distilled | archived
priority: P0 | P1 | P2 | P3
source:   web | local | email | clip | manual
```

---

## 三向量检索

```python
# 入库（三向量）
from oak.vector import Embedder, ChromaStore

embedder = Embedder(model="bge-m3")
store = ChromaStore(persist_dir=Path("D:/AKO_knowledge/chroma_db"))

result = await embedder.encode_triple("文档内容")
store.add_document_triple(
    doc_id="doc-xxx",
    dense_embedding=result["dense_vec"],
    content="文档内容",
    sparse_lexicon=result["sparse_lexicon"],
)

# 检索（复用 HybridRetriever）
from hybrid_retrieval import HybridRetriever
retriever = HybridRetriever(collection=store.get_collection())
results = retriever.search("查询内容", top_k=5)
```

---

## LLM 调用链路

```
Ollama (本地 qwen2.5:7b)
    ↓ 失败
MiniMax (远程 abab6.5s-chat)
    ↓ 失败
抛出 LLMError
```

---

## 发酵周期

| 周期 | 时间 | 动作 |
|------|------|------|
| 微发酵 | 实时 | 新文档 → 关联建议 |
| 日发酵 | 02:00 | 聚类 → MOC |
| 周发酵 | 周日 04:00 | 蒸馏报告 |
| 月发酵 | 每月 1 日 | 图谱重构 |

---

*OAK Agent v0.1*
