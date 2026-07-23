# OAK Agent — 提示词系统 v0.1

> 交付 Qoder 的 LLM Prompt 模板  
> 文档编号：OAK-PROMPT-001  |  状态：P0 基座提示词

---

## 1. 提示词设计哲学

1. **结构化输出**：所有 LLM 调用必须输出 JSON 或 YAML，禁止自由文本
2. **少样本学习**：关键任务必须提供 2-3 个示例
3. **确定性约束**：temperature 统一设为 0.3，max_tokens 按需限制
4. **中文语境**：用户母语为中文，LLM 输出以中文为主，技术术语保留英文

---

## 2. 提示词模板

### 2.1 P0-INGEST-001：文档摘要生成

```yaml
name: summarize_document
system: |
  你是一位知识管理专家。你的任务是将文档压缩为高密度摘要。
  遵循 Karpathy 的"压缩即智能"原则：好的摘要应该保留核心信息，去除冗余修辞。
  
  输出格式：JSON
  temperature: 0.3
  max_tokens: 512

user: |
  请为以下文档生成结构化摘要：

  === 文档开始 ===
  {document_content}
  === 文档结束 ===

  要求：
  1. 用 3-5 句话概括核心观点
  2. 提取 3-7 个关键实体（人名、机构、技术术语、项目名）
  3. 用 1-2 句话说明这篇文档的"知识价值"（为什么值得保存）
  4. 如果文档涉及技术方案，列出 1-3 个关键参数或决策点

  输出格式（严格 JSON）：
  {{
    "summary": "...",
    "entities": ["实体1", "实体2", ...],
    "value_proposition": "...",
    "key_decisions": ["决策1", ...]  // 如无不填
  }}
```

### 2.2 P0-DIGEST-001：标签推断

```yaml
name: infer_tags
system: |
  你是一位标签系统工程师。根据文档内容，从预定义标签体系中选择最匹配的标签。
  标签选择必须有明确依据，禁止臆造标签。
  
  temperature: 0.2
  max_tokens: 256

user: |
  请为以下文档推断标签：

  === 文档标题 ===
  {title}
  === 文档摘要 ===
  {summary}
  === 关键实体 ===
  {entities}

  可用标签体系：
  
  #type（内容类型）：
  - article: 文章、博客、阅读材料
  - paper: 学术论文、技术报告
  - note: 个人笔记、随笔
  - meeting: 会议纪要、讨论记录
  - idea: 灵感、想法、待验证假设
  - reference: 参考资料、速查、手册
  
  #domain（领域）：
  - tech: 技术、工程、软件、硬件
  - biz: 商业、市场、运营、管理
  - design: 设计、UI/UX、建筑、美学
  - research: 研究、实验、数据、分析
  - personal: 个人成长、健康、生活
  - project: 项目文档、方案、计划
  
  #priority（优先级，由内容重要性推断）：
  - P0: 核心业务/技术决策，影响重大
  - P1: 重要参考，经常查阅
  - P2: 一般资料，按需使用
  - P3: 归档备查，低优先级

  输出格式（严格 JSON）：
  {{
    "tags": [
      {{"tag": "type/article", "confidence": 0.95, "reason": "..."}},
      {{"tag": "domain/tech", "confidence": 0.88, "reason": "..."}},
      {{"tag": "priority/P1", "confidence": 0.72, "reason": "..."}}
    ]
  }}
```

### 2.3 P0-FERMENT-001：关联发现（Serendipity Link）

```yaml
name: discover_links
system: |
  你是一位知识策展人。你的任务是发现两篇文档之间"非显而易见的关联"。
  不要只找字面相似，要寻找概念桥接、方法迁移、互补视角。
  
  temperature: 0.4  # 稍高，鼓励创造性关联
  max_tokens: 384

user: |
  请分析以下两篇文档，判断是否存在值得建立的关联：

  === 文档 A ===
  标题：{doc_a_title}
  摘要：{doc_a_summary}
  实体：{doc_a_entities}
  
  === 文档 B ===
  标题：{doc_b_title}
  摘要：{doc_b_summary}
  实体：{doc_b_entities}
  
  分析维度：
  1. 直接关联：是否有共同实体、相同主题？
  2. 方法迁移：A 的方法能否应用于 B 的问题？
  3. 概念桥接：是否存在一个中间概念连接两者？
  4. 互补视角：两者是否从不同角度看待同一现象？

  输出格式（严格 JSON）：
  {{
    "should_link": true/false,
    "link_type": "direct|method|bridge|complementary",
    "confidence": 0.0-1.0,
    "reason": "具体说明为什么应该关联...",
    "suggested_link_text": "用于双向链接的文本，如'参见[[文档B]]的XX视角'"
  }}
  
  如果 should_link 为 false，reason 说明为什么不关联。
```

### 2.4 P0-FERMENT-002：MOC 自动生成

```yaml
name: generate_moc
system: |
  你是一位知识架构师。根据一组相关文档，生成一个 Map of Content（MOC）。
  MOC 不是简单罗列，而是组织为"知识图谱的入口"。
  
  temperature: 0.3
  max_tokens: 1024

user: |
  请为以下主题生成 MOC：

  主题名称：{topic_name}
  涉及文档数：{doc_count}
  
  === 文档列表 ===
  {doc_list}
  
  === 已发现关联 ===
  {relations}

  MOC 结构要求：
  1. 一句话定义主题
  2. 核心节点（2-5 个，最重要的子主题）
  3. 关联发现（跨文档的意外连接，1-3 个）
  4. 待发酵节点（孤立但有潜力的节点，0-3 个）
  5. 行动项（基于现有知识，建议下一步）

  输出格式：严格 Markdown（Obsidian 兼容），使用双向链接 [[...]]
```

**示例输出：**

```markdown
---
tags: [MOC, auto-generated]
date: {date}
fermentation_id: {fermentation_id}
---

# MOC: {topic_name}

> {topic_definition}

## 核心节点
- [[节点1]] — {一句话说明}
- [[节点2]] — {一句话说明}
...

## 关联发现
- [[节点A]] ↔ [[节点B]]: {关联说明}

## 待发酵
- [[孤立节点]]（仅出现 1 次，等待更多关联）

## 行动项
- [ ] {基于知识的建议}

---
*本 MOC 由 OAK Fermentation Engine 自动生成，可人工修订。*
```

### 2.5 P0-FERMENT-003：知识蒸馏（Distillation）

```yaml
name: distill_knowledge
system: |
  你是一位知识提炼师。将多个松散笔记压缩为一篇高密度知识晶体。
  去重、合并冲突、提取共识、标注分歧。
  
  temperature: 0.2
  max_tokens: 2048

user: |
  请将以下 {n} 篇相关笔记蒸馏为一篇专题笔记：

  === 源笔记列表 ===
  {source_notes}

  蒸馏要求：
  1. 用 1 段话概括整个主题的核心共识
  2. 分节展开，每节对应一个子主题
  3. 如果源笔记存在冲突观点，用"⚠️ 分歧"标注
  4. 提取所有可复用的方法/参数/决策点
  5. 保留所有原始笔记的双向链接，便于溯源

  输出：Obsidian 兼容 Markdown，使用标准 Frontmatter
```

---

## 3. 提示词管理代码规范

```python
# 所有提示词必须注册到 PromptRegistry，禁止硬编码
from enum import Enum
from dataclasses import dataclass
from pathlib import Path
import yaml

class PromptName(str, Enum):
    SUMMARIZE = "summarize_document"
    INFER_TAGS = "infer_tags"
    DISCOVER_LINKS = "discover_links"
    GENERATE_MOC = "generate_moc"
    DISTILL = "distill_knowledge"

@dataclass
class PromptTemplate:
    name: PromptName
    system: str
    user: str
    temperature: float = 0.3
    max_tokens: int = 512
    
    def format(self, **kwargs) -> dict:
        return {
            "system": self.system,
            "user": self.user.format(**kwargs),
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

class PromptRegistry:
    """提示词注册表，支持从 YAML 文件热加载"""
    
    def __init__(self, prompt_dir: Path):
        self._prompts: dict[PromptName, PromptTemplate] = {}
        self._prompt_dir = prompt_dir
        self._load_all()
    
    def _load_all(self):
        for yaml_file in self._prompt_dir.glob("*.yaml"):
            data = yaml.safe_load(yaml_file.read_text())
            prompt = PromptTemplate(
                name=PromptName(data["name"]),
                system=data["system"],
                user=data["user"],
                temperature=data.get("temperature", 0.3),
                max_tokens=data.get("max_tokens", 512),
            )
            self._prompts[prompt.name] = prompt
    
    def get(self, name: PromptName) -> PromptTemplate:
        if name not in self._prompts:
            raise KeyError(f"Prompt '{name}' not found. Available: {list(self._prompts.keys())}")
        return self._prompts[name]
    
    def reload(self):
        """热重载，提示词变更无需重启服务"""
        self._prompts.clear()
        self._load_all()
        logger.info("prompts_reloaded", count=len(self._prompts))
```

---

## 4. LLM 调用参数矩阵

| 任务 | 模型 | temperature | max_tokens | 超时 |
|------|------|-------------|------------|------|
| 摘要生成 | qwen2.5:7b | 0.3 | 512 | 10s |
| 标签推断 | qwen2.5:7b | 0.2 | 256 | 10s |
| 关联发现 | qwen2.5:7b | 0.4 | 384 | 15s |
| MOC 生成 | qwen2.5:14b / kimi | 0.3 | 1024 | 30s |
| 知识蒸馏 | qwen2.5:14b / kimi | 0.2 | 2048 | 60s |
| 回退模型 | kimi-v1-8k | 0.3 | 按任务 | 30s |

---

## 5. 输出格式校验

```python
import json
from jsonschema import validate, ValidationError

# 每个提示词的输出必须有 JSON Schema 校验
TAG_INFERENCE_SCHEMA = {
    "type": "object",
    "required": ["tags"],
    "properties": {
        "tags": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["tag", "confidence", "reason"],
                "properties": {
                    "tag": {"type": "string", "pattern": "^(type|domain|status|priority|source)/"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "reason": {"type": "string", "minLength": 5}
                }
            }
        }
    }
}

def parse_llm_json(raw: str, schema: dict) -> dict:
    """安全解析 LLM 输出，失败时返回空并告警"""
    try:
        # 清理可能的 markdown 代码块
        cleaned = raw.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:].strip()
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3].strip()
        
        data = json.loads(cleaned)
        validate(data, schema)
        return data
    except (json.JSONDecodeError, ValidationError) as e:
        logger.error("llm_output_parse_failed", raw=raw[:200], error=str(e))
        return {}  # 返回空，触发降级策略
```

---

*提示词系统结束 — Qoder 据此实现 LLM 调用层*
