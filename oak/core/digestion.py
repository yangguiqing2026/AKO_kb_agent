"""Digestion Engine — 消化引擎

将 Inbox 中的原始文档分解为结构化知识单元：
Frontmatter 解析 → 正文提取 → 分块 → LLM 摘要/实体/标签 → Embedding → 分类
"""

import asyncio
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from oak.config import OAKConfig
from oak.exceptions import DigestionError
from oak.graph.entity_graph import EntityGraph
from oak.llm.output_parser import SUMMARIZE_SCHEMA, TAG_INFERENCE_SCHEMA, parse_llm_json
from oak.llm.prompts import PromptName
from oak.llm.router import LLMRouter
from oak.models.document import Chunk, Document, Entity
from oak.models.tag import Tag, TagType, Taxonomy
from oak.utils.file_utils import read_markdown, write_markdown
from oak.utils.logging import logger
from oak.utils.text_utils import chunk_text, clean_text
from oak.vector.chroma_store import ChromaStore
from oak.vector.embedder import Embedder


class DigestionEngine:
    """消化引擎：将原始文档转化为结构化知识单元"""

    def __init__(
        self,
        config: OAKConfig,
        llm_router: LLMRouter,
        embedder: Embedder,
        chroma_store: ChromaStore,
        entity_graph: EntityGraph,
        taxonomy: Optional[Taxonomy] = None,
    ):
        self.config = config
        self.llm = llm_router
        self.embedder = embedder
        self.chroma = chroma_store
        self.graph = entity_graph
        self.taxonomy = taxonomy or Taxonomy()
        self.executor = ThreadPoolExecutor(max_workers=4)

    async def digest(self, doc: Document) -> Document:
        """消化单个文档

        管线：摘要 → 实体提取 → 标签推断 → 分块 → 嵌入 → 入库
        """
        logger.info("digestion_start", doc_id=doc.id, title=doc.title)

        try:
            # 1. LLM 摘要 + 实体提取
            doc = await self._extract_summary_and_entities(doc)

            # 2. 标签推断（三层：Rule → Embedding → LLM）
            doc = await self._infer_tags(doc)

            # 3. 分块
            doc.chunks = chunk_text(
                doc.content,
                chunk_size=self.config.digestion.chunk_size,
                chunk_overlap=self.config.digestion.chunk_overlap,
            )

            # 4. 三向量嵌入（Dense + Sparse + ColBERT）
            triple_result = None
            try:
                # 限制嵌入长度，避免超出模型上下文限制
                embed_content = doc.content[:2000] if len(doc.content) > 2000 else doc.content
                # 添加强制超时保护
                triple_result = await asyncio.wait_for(
                    self.embedder.encode_triple(embed_content),
                    timeout=45
                )
                doc.embeddings = triple_result.get("dense_vec", [])
            except asyncio.TimeoutError:
                logger.warning("digestion_embedding_timeout", doc_id=doc.id)
            except Exception as e:
                logger.warning("digestion_embedding_failed", doc_id=doc.id, error=str(e))

            # 5. 存入向量库（三向量 metadata）
            if doc.embeddings and triple_result:
                self.chroma.add_document_triple(
                    doc_id=doc.id,
                    dense_embedding=doc.embeddings,
                    content=doc.content,
                    sparse_lexicon=triple_result.get("sparse_lexicon", {}),
                    extra_metadata={
                        "title": doc.title,
                        "tags": ",".join(t.full_name for t in doc.tags),
                        "source_type": doc.source_type,
                    },
                )
            elif doc.embeddings:
                # 降级：仅 Dense
                self.chroma.add_document(
                    doc_id=doc.id,
                    embedding=doc.embeddings,
                    content=doc.content,
                    metadata={
                        "title": doc.title,
                        "tags": ",".join(t.full_name for t in doc.tags),
                        "source_type": doc.source_type,
                    },
                )

            # 6. 更新实体图谱
            self.graph.add_document_entities(doc.id, doc.entities)

            # 7. 更新状态标签
            doc.tags = [t for t in doc.tags if t.category != TagType.STATUS]
            doc.tags.append(Tag(name="digested", category=TagType.STATUS, confidence=1.0, source="rule"))

            logger.info("digestion_success", doc_id=doc.id, tags=len(doc.tags), chunks=len(doc.chunks))
            return doc

        except Exception as e:
            logger.error("digestion_failed", doc_id=doc.id, error=str(e))
            raise DigestionError(f"Digestion failed for {doc.id}: {e}") from e

    async def digest_batch(self, docs: List[Document]) -> List[Document]:
        """批量消化文档（并发）"""
        logger.info("digestion_batch_start", count=len(docs))

        async def _digest_single(doc: Document) -> Document:
            return await self.digest(doc)

        tasks = [_digest_single(doc) for doc in docs]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        successful = []
        for r in results:
            if isinstance(r, Document):
                successful.append(r)
            else:
                logger.error("digestion_batch_item_failed", error=str(r))

        logger.info("digestion_batch_complete", total=len(docs), success=len(successful))
        return successful

    async def _extract_summary_and_entities(self, doc: Document) -> Document:
        """调用 LLM 生成摘要和提取实体"""
        try:
            raw = await self.llm.generate(
                prompt_name=PromptName.SUMMARIZE,
                document_content=doc.content[:4000],  # 限制输入长度
            )
            data = parse_llm_json(raw, SUMMARIZE_SCHEMA)

            if data:
                doc.summary = data.get("summary", "")
                doc.key_decisions = data.get("key_decisions", [])

                # 解析实体
                for entity_name in data.get("entities", []):
                    doc.entities.append(Entity(
                        name=entity_name,
                        entity_type="concept",
                        confidence=0.8,
                    ))

            logger.debug("summary_extracted", doc_id=doc.id, entities=len(doc.entities))

        except Exception as e:
            logger.warning("summary_extraction_failed", doc_id=doc.id, error=str(e))
            # 降级：使用内容前 200 字作为摘要
            doc.summary = doc.content[:200] + "..." if len(doc.content) > 200 else doc.content

        return doc

    async def _infer_tags(self, doc: Document) -> Document:
        """三层标签推断：Rule → Embedding → LLM"""

        # Layer 1: Rule-based
        rule_tags = self._rule_based_tags(doc)
        for tag in rule_tags:
            if not any(t.category == tag.category and t.name == tag.name for t in doc.tags):
                doc.tags.append(tag)

        # Layer 2 + 3: LLM 推断（当 Rule 不够时）
        try:
            entities_str = ", ".join(e.name for e in doc.entities) if doc.entities else "无"
            raw = await self.llm.generate(
                prompt_name=PromptName.INFER_TAGS,
                title=doc.title,
                summary=doc.summary or doc.content[:500],
                entities=entities_str,
            )
            data = parse_llm_json(raw, TAG_INFERENCE_SCHEMA)

            if data:
                for tag_data in data.get("tags", []):
                    tag_str = tag_data.get("tag", "")
                    confidence = tag_data.get("confidence", 0.5)
                    parts = tag_str.split("/", 1)
                    if len(parts) == 2:
                        category_str, name = parts
                        try:
                            category = TagType(category_str)
                            # 避免重复
                            if not any(t.category == category and t.name == name for t in doc.tags):
                                doc.tags.append(Tag(
                                    name=name,
                                    category=category,
                                    confidence=confidence,
                                    source="llm",
                                ))
                        except ValueError:
                            pass

        except Exception as e:
            logger.warning("llm_tag_inference_failed", doc_id=doc.id, error=str(e))

        return doc

    def _rule_based_tags(self, doc: Document) -> List[Tag]:
        """基于规则的标签推断"""
        tags: List[Tag] = []
        title_lower = doc.title.lower()
        content_lower = doc.content.lower()
        source_path = (doc.source_path or "").lower()

        # 内容类型推断
        type_keywords = {
            "article": ["文章", "博客", "blog", "article", "阅读"],
            "paper": ["论文", "paper", "研究", "学术", "journal"],
            "note": ["笔记", "note", "随笔", "记录"],
            "meeting": ["会议", "meeting", "纪要", "讨论记录"],
            "idea": ["想法", "idea", "灵感", "思考"],
            "reference": ["参考", "reference", "手册", "速查", "manual"],
        }
        for type_name, keywords in type_keywords.items():
            if any(kw in title_lower or kw in content_lower[:500] for kw in keywords):
                tags.append(Tag(name=type_name, category=TagType.TYPE, confidence=0.7, source="rule"))
                break

        # 领域推断
        domain_keywords = {
            "tech": ["代码", "编程", "软件", "架构", "code", "tech", "python", "api"],
            "biz": ["商业", "市场", "运营", "管理", "business", "营销"],
            "design": ["设计", "UI", "UX", "建筑", "美学", "design"],
            "research": ["研究", "实验", "数据", "分析", "research", "实验"],
            "project": ["项目", "方案", "计划", "project", "里程碑"],
        }
        for domain_name, keywords in domain_keywords.items():
            if any(kw in title_lower or kw in content_lower[:500] for kw in keywords):
                tags.append(Tag(name=domain_name, category=TagType.DOMAIN, confidence=0.65, source="rule"))
                break

        return tags
