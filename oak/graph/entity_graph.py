"""知识图谱 — 基于 NetworkX 的实体图"""

from typing import Dict, List, Optional, Set, Tuple

import networkx as nx

from oak.models.document import Entity
from oak.utils.logging import logger


class EntityGraph:
    """实体共现图谱，用于关联发现"""

    def __init__(self):
        self._graph = nx.Graph()
        # entity_name -> set of doc_ids
        self._entity_docs: Dict[str, Set[str]] = {}

    def add_document_entities(self, doc_id: str, entities: List[Entity]) -> None:
        """将文档的实体加入图谱"""
        self._graph.add_node(doc_id, node_type="document")

        for entity in entities:
            entity_node = f"entity:{entity.name}"
            self._graph.add_node(entity_node, node_type="entity", entity_type=entity.entity_type)
            self._graph.add_edge(doc_id, entity_node, weight=entity.occurrences)

            if entity.name not in self._entity_docs:
                self._entity_docs[entity.name] = set()
            self._entity_docs[entity.name].add(doc_id)

        logger.debug("entity_graph_updated", doc_id=doc_id, entity_count=len(entities))

    def get_shared_entities(self, doc_a_id: str, doc_b_id: str) -> List[str]:
        """获取两篇文档共享的实体"""
        a_entities = set()
        b_entities = set()

        for neighbor in self._graph.neighbors(doc_a_id):
            if neighbor.startswith("entity:"):
                a_entities.add(neighbor[7:])

        for neighbor in self._graph.neighbors(doc_b_id):
            if neighbor.startswith("entity:"):
                b_entities.add(neighbor[7:])

        return list(a_entities & b_entities)

    def get_entity_documents(self, entity_name: str) -> Set[str]:
        """获取包含某实体的所有文档"""
        return self._entity_docs.get(entity_name, set())

    def get_co_occurring_entities(self, entity_name: str, top_k: int = 10) -> List[Tuple[str, int]]:
        """获取与某实体共现最频繁的其他实体"""
        entity_node = f"entity:{entity_name}"
        if entity_node not in self._graph:
            return []

        # 找到所有通过文档节点连接的实体
        co_occurrence: Dict[str, int] = {}
        for doc_id in self._entity_docs.get(entity_name, set()):
            for neighbor in self._graph.neighbors(doc_id):
                if neighbor.startswith("entity:") and neighbor != entity_node:
                    name = neighbor[7:]
                    co_occurrence[name] = co_occurrence.get(name, 0) + 1

        sorted_entities = sorted(co_occurrence.items(), key=lambda x: x[1], reverse=True)
        return sorted_entities[:top_k]

    def get_document_neighbors(self, doc_id: str) -> List[Tuple[str, int]]:
        """通过共享实体找到与某文档最相关的其他文档"""
        if doc_id not in self._graph:
            return []

        neighbor_docs: Dict[str, int] = {}
        for entity_node in self._graph.neighbors(doc_id):
            if entity_node.startswith("entity:"):
                entity_name = entity_node[7:]
                for related_doc in self._entity_docs.get(entity_name, set()):
                    if related_doc != doc_id:
                        neighbor_docs[related_doc] = neighbor_docs.get(related_doc, 0) + 1

        return sorted(neighbor_docs.items(), key=lambda x: x[1], reverse=True)

    @property
    def entity_count(self) -> int:
        """实体数量"""
        return sum(1 for _, d in self._graph.nodes(data=True) if d.get("node_type") == "entity")

    @property
    def document_count(self) -> int:
        """图谱中的文档数量"""
        return sum(1 for _, d in self._graph.nodes(data=True) if d.get("node_type") == "document")

    def get_stats(self) -> dict:
        """图谱统计信息"""
        return {
            "nodes": self._graph.number_of_nodes(),
            "edges": self._graph.number_of_edges(),
            "entities": self.entity_count,
            "documents": self.document_count,
        }
