"""Fermentation Engine — 发酵引擎

让知识自行产生连接：关联发现、MOC 生成、知识蒸馏、发酵评分。
"""

import math
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

from oak.config import OAKConfig
from oak.exceptions import FermentationError
from oak.graph.entity_graph import EntityGraph
from oak.llm.output_parser import LINK_DISCOVERY_SCHEMA, parse_llm_json
from oak.llm.prompts import PromptName
from oak.llm.router import LLMRouter
from oak.models.document import Document
from oak.models.moc import MOC, MOCNode, MOCRelation
from oak.models.tag import Tag, TagType
from oak.utils.logging import logger
from oak.vector.chroma_store import ChromaStore
from oak.vector.embedder import Embedder


class FermentationScore:
    """发酵评分计算器

    评分 = 连接密度 × 0.4 + 时效权重 × 0.3 + 交互权重 × 0.2 + 质量权重 × 0.1
    """

    def compute(self, doc: Document) -> float:
        link_density = len(doc.outgoing_links) + len(doc.incoming_links)
        days_since = (datetime.utcnow() - doc.modified_time).days
        recency = math.exp(-days_since / 30.0)  # 30 天衰减
        access_score = math.log(1 + doc.access_count)
        quality = len(doc.content) / 1000.0  # 千字为单位

        score = link_density * 0.4 + recency * 0.3 + access_score * 0.2 + min(quality, 10) * 0.1
        return round(score, 4)


class FermentationEngine:
    """发酵引擎：关联发现 + MOC 生成 + 知识蒸馏"""

    def __init__(
        self,
        config: OAKConfig,
        llm_router: LLMRouter,
        embedder: Embedder,
        chroma_store: ChromaStore,
        entity_graph: EntityGraph,
    ):
        self.config = config
        self.llm = llm_router
        self.embedder = embedder
        self.chroma = chroma_store
        self.graph = entity_graph
        self.scorer = FermentationScore()

    async def micro_ferment(self, doc: Document) -> List[Dict]:
        """微发酵：新文档入库时的即时关联检索

        Returns:
            关联建议列表
        """
        logger.info("micro_ferment_start", doc_id=doc.id)
        suggestions = []

        if not doc.embeddings:
            try:
                doc.embeddings = await self.embedder.embed_text(doc.content)
            except Exception as e:
                logger.warning("micro_ferment_embedding_failed", doc_id=doc.id, error=str(e))
                return suggestions

        # 1. 向量邻居检索
        neighbors = self.chroma.query(embedding=doc.embeddings, k=5)

        # 2. 实体共现检测
        for neighbor_id, neighbor_content, distance, metadata in neighbors:
            if neighbor_id == doc.id:
                continue

            shared = self.graph.get_shared_entities(doc.id, neighbor_id)
            if shared:
                suggestions.append({
                    "doc_a": doc.id,
                    "doc_b": neighbor_id,
                    "type": "direct",
                    "shared_entities": shared,
                    "confidence": max(0.5, 1.0 - distance),
                })

        # 3. 对高相似度但无共享实体的邻居，调用 LLM 判断语义桥接
        for neighbor_id, neighbor_content, distance, metadata in neighbors:
            if neighbor_id == doc.id:
                continue
            if distance > (1.0 - self.config.fermentation.similarity_threshold):
                continue
            if any(s["doc_b"] == neighbor_id for s in suggestions):
                continue

            try:
                raw = await self.llm.generate(
                    prompt_name=PromptName.DISCOVER_LINKS,
                    doc_a_title=doc.title,
                    doc_a_summary=doc.summary or doc.content[:300],
                    doc_a_entities=", ".join(e.name for e in doc.entities),
                    doc_b_title=metadata.get("title", neighbor_id[:20]),
                    doc_b_summary=neighbor_content[:300],
                    doc_b_entities="",
                )
                data = parse_llm_json(raw, LINK_DISCOVERY_SCHEMA)
                if data and data.get("should_link"):
                    suggestions.append({
                        "doc_a": doc.id,
                        "doc_b": neighbor_id,
                        "type": data.get("link_type", "bridge"),
                        "reason": data.get("reason", ""),
                        "confidence": data.get("confidence", 0.5),
                    })
            except Exception as e:
                logger.warning("link_discovery_failed", doc_a=doc.id, doc_b=neighbor_id, error=str(e))

        logger.info("micro_ferment_complete", doc_id=doc.id, suggestions=len(suggestions))
        return suggestions

    async def daily_ferment(self, recent_docs: List[Document]) -> List[MOC]:
        """日发酵：对昨日所有新文档聚类 → 生成/更新 MOC"""
        logger.info("daily_ferment_start", doc_count=len(recent_docs))
        mocs = []

        if len(recent_docs) < self.config.fermentation.min_cluster_size:
            logger.info("daily_ferment_skip_too_few", count=len(recent_docs))
            return mocs

        # 简单聚类：按标签 domain 分组
        clusters = self._cluster_by_domain(recent_docs)

        for topic_name, docs in clusters.items():
            if len(docs) < 2:
                continue

            try:
                moc = await self._generate_moc(topic_name, docs)
                if moc:
                    mocs.append(moc)
            except Exception as e:
                logger.warning("daily_moc_generation_failed", topic=topic_name, error=str(e))

        logger.info("daily_ferment_complete", mocs_generated=len(mocs))
        return mocs

    async def weekly_ferment(self, all_docs: List[Document]) -> Dict:
        """周发酵：全库主题漂移检测 → 生成专题蒸馏报告"""
        logger.info("weekly_ferment_start", total_docs=len(all_docs))

        # 计算所有文档的发酵评分
        scored_docs = []
        for doc in all_docs:
            doc.fermentation_score = self.scorer.compute(doc)
            scored_docs.append(doc)

        scored_docs.sort(key=lambda d: d.fermentation_score, reverse=True)

        # 找出高分但缺少连接的文档
        high_score_isolated = [
            d for d in scored_docs[:20]
            if len(d.outgoing_links) + len(d.incoming_links) == 0
        ]

        report = {
            "total_docs": len(all_docs),
            "top_scored": [(d.id, d.title, d.fermentation_score) for d in scored_docs[:10]],
            "isolated_high_score": [(d.id, d.title) for d in high_score_isolated],
            "timestamp": datetime.utcnow().isoformat(),
        }

        logger.info("weekly_ferment_complete", report_keys=list(report.keys()))
        return report

    async def _generate_moc(self, topic_name: str, docs: List[Document]) -> Optional[MOC]:
        """为某个主题生成 MOC"""
        now = datetime.utcnow()
        fermentation_id = f"fc-{now.strftime('%Y%m%d')}-{abs(hash(topic_name)) % 1000:03d}"

        # 构建文档列表摘要
        doc_list = "\n".join(
            f"- [{d.title}] (id={d.id}) {d.summary[:100]}"
            for d in docs
        )

        # 构建关联信息
        relations = []
        for i, doc_a in enumerate(docs):
            for doc_b in docs[i + 1:]:
                shared = self.graph.get_shared_entities(doc_a.id, doc_b.id)
                if shared:
                    relations.append(f"- {doc_a.title} ↔ {doc_b.title}: 共享实体 {', '.join(shared)}")
        relations_str = "\n".join(relations) if relations else "暂无显式关联"

        try:
            raw = await self.llm.generate(
                prompt_name=PromptName.GENERATE_MOC,
                topic_name=topic_name,
                doc_count=len(docs),
                doc_list=doc_list,
                relations=relations_str,
            )

            # 构建 MOC 对象
            nodes = [
                MOCNode(doc_id=d.id, title=d.title, is_core=(i < 3))
                for i, d in enumerate(docs)
            ]

            moc = MOC(
                fermentation_id=fermentation_id,
                topic_name=topic_name,
                topic_definition=f"自动聚合了 {len(docs)} 篇相关笔记",
                nodes=nodes,
                source_doc_ids=[d.id for d in docs],
            )

            logger.info("moc_generated", topic=topic_name, nodes=len(nodes))
            return moc

        except Exception as e:
            logger.warning("moc_generation_failed", topic=topic_name, error=str(e))
            return None

    async def monthly_ferment(self, all_docs: List[Document]) -> Dict:
        """月发酵：全库知识图谱重构 → 生成图谱可视化报告"""
        logger.info("monthly_ferment_start", total_docs=len(all_docs))

        # 重新计算全库发酵评分
        scored_docs = []
        for doc in all_docs:
            doc.fermentation_score = self.scorer.compute(doc)
            scored_docs.append(doc)

        scored_docs.sort(key=lambda d: d.fermentation_score, reverse=True)

        # 图谱统计
        graph_stats = self.graph.get_stats()

        # 发现新兴主题集群
        clusters = self._cluster_by_domain(all_docs)
        cluster_summary = {
            domain: {"doc_count": len(docs), "avg_score": sum(d.fermentation_score for d in docs) / max(len(docs), 1)}
            for domain, docs in clusters.items()
        }

        # 识别知识孤岛（高评分但零连接的文档）
        isolated = [
            {"id": d.id, "title": d.title, "score": d.fermentation_score}
            for d in scored_docs
            if len(d.outgoing_links) + len(d.incoming_links) == 0 and d.fermentation_score > 1.0
        ]

        # 识别高度连接的热点文档
        hotspots = [
            {"id": d.id, "title": d.title, "links": len(d.outgoing_links) + len(d.incoming_links)}
            for d in scored_docs[:30]
            if len(d.outgoing_links) + len(d.incoming_links) >= 5
        ]
        hotspots.sort(key=lambda h: h["links"], reverse=True)

        report = {
            "report_type": "monthly",
            "total_docs": len(all_docs),
            "graph_stats": graph_stats,
            "cluster_summary": cluster_summary,
            "top_scored": [(d.id, d.title, d.fermentation_score) for d in scored_docs[:10]],
            "isolated_high_score": isolated,
            "hotspot_docs": hotspots[:10],
            "timestamp": datetime.utcnow().isoformat(),
        }

        logger.info("monthly_ferment_complete",
                     total=len(all_docs),
                     isolated=len(isolated),
                     hotspots=len(hotspots))
        return report

    async def distill(self, source_docs: List[Document], topic_name: str) -> str:
        """知识蒸馏：将多个松散笔记压缩为一篇高密度知识晶体"""
        logger.info("distillation_start", topic=topic_name, sources=len(source_docs))

        source_notes = "\n\n".join(
            f"=== {d.title} (id={d.id}) ===\n{d.content[:800]}"
            for d in source_docs
        )

        try:
            result = await self.llm.generate(
                prompt_name=PromptName.DISTILL,
                n=len(source_docs),
                source_notes=source_notes,
            )
            logger.info("distillation_complete", topic=topic_name, length=len(result))
            return result
        except Exception as e:
            logger.error("distillation_failed", topic=topic_name, error=str(e))
            raise FermentationError(f"Distillation failed: {e}") from e

    def _cluster_by_domain(self, docs: List[Document]) -> Dict[str, List[Document]]:
        """按 domain 标签简单聚类"""
        clusters: Dict[str, List[Document]] = {}
        for doc in docs:
            domain_tags = [t for t in doc.tags if t.category == TagType.DOMAIN]
            if domain_tags:
                domain = domain_tags[0].name
            else:
                domain = "general"
            clusters.setdefault(domain, []).append(doc)
        return clusters
