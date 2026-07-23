"""ChromaDB 向量存储封装 — 支持 bge-m3 三向量 (Dense + Sparse + ColBERT)"""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import chromadb
from chromadb.config import Settings

from oak.utils.logging import logger


class ChromaStore:
    """ChromaDB 本地向量存储（兼容 bge-m3 三向量混合检索）

    每个文档存储:
    - embedding: Dense 向量 (1024-dim for bge-m3)
    - document: 原文
    - metadata.sparse_lexicon: JSON 稀疏词表
    - metadata.colbert_tokens: JSON ColBERT token 列表
    """

    def __init__(self, persist_dir: Path, collection_name: str = "oak_documents",
                 hub_persist_dir: str = "", hub_collection: str = ""):
        self.persist_dir = persist_dir
        persist_dir.mkdir(parents=True, exist_ok=True)

        self._client = chromadb.PersistentClient(
            path=str(persist_dir),
            settings=Settings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

        # Hub 双写客户端（可选）
        self._hub_client = None
        self._hub_collection = None
        if hub_persist_dir and hub_collection:
            try:
                self._hub_client = chromadb.PersistentClient(
                    path=hub_persist_dir,
                    settings=Settings(anonymized_telemetry=False),
                )
                self._hub_collection = self._hub_client.get_or_create_collection(
                    name=hub_collection,
                    metadata={"hnsw:space": "cosine"},
                )
                logger.info("chroma_hub_connected",
                            collection=hub_collection,
                            path=hub_persist_dir,
                            count=self._hub_collection.count())
            except Exception as e:
                logger.warning("chroma_hub_connect_failed", error=str(e))

        logger.info("chroma_store_initialized",
                     collection=collection_name,
                     count=self._collection.count(),
                     path=str(persist_dir))

    def _dual_write_to_hub(
        self,
        doc_id: str,
        embedding: List[float],
        content: str,
        metadata: Dict,
    ) -> None:
        """双写到 Hub ChromaDB"""
        if not self._hub_collection:
            return
        hub_meta = {**metadata, "source": "oak_kb_agent"}
        try:
            self._hub_collection.upsert(
                ids=[doc_id],
                embeddings=[embedding],
                documents=[content],
                metadatas=[hub_meta],
            )
            logger.debug("chroma_hub_dual_write", doc_id=doc_id)
        except Exception as e:
            logger.warning("chroma_hub_write_failed", doc_id=doc_id, error=str(e))

    def add_document(
        self,
        doc_id: str,
        embedding: List[float],
        content: str,
        metadata: Optional[Dict] = None,
    ) -> None:
        """添加文档到向量库（含三向量 metadata）"""
        meta = metadata or {}
        self._collection.upsert(
            ids=[doc_id],
            embeddings=[embedding],
            documents=[content],
            metadatas=[meta],
        )
        self._dual_write_to_hub(doc_id, embedding, content, meta)
        logger.debug("chroma_doc_added", doc_id=doc_id)

    def add_document_triple(
        self,
        doc_id: str,
        dense_embedding: List[float],
        content: str,
        sparse_lexicon: Dict[str, float],
        colbert_tokens: Optional[List[Dict]] = None,
        extra_metadata: Optional[Dict] = None,
    ) -> None:
        """添加文档（完整三向量）

        Args:
            doc_id: 文档 ID
            dense_embedding: Dense 向量
            content: 原文
            sparse_lexicon: 稀疏词表 {token: weight}
            colbert_tokens: ColBERT token embeddings
            extra_metadata: 额外 metadata
        """
        metadata = extra_metadata or {}
        metadata["sparse_lexicon"] = json.dumps(sparse_lexicon, ensure_ascii=False)
        if colbert_tokens:
            metadata["colbert_tokens"] = json.dumps(colbert_tokens, ensure_ascii=False)
        else:
            # 降级：从 sparse_lexicon 的 keys 构建简化 colbert
            metadata["colbert_tokens"] = json.dumps(
                [{"token": t} for t in sparse_lexicon.keys()],
                ensure_ascii=False,
            )

        self._collection.upsert(
            ids=[doc_id],
            embeddings=[dense_embedding],
            documents=[content],
            metadatas=[metadata],
        )
        self._dual_write_to_hub(doc_id, dense_embedding, content, metadata)
        logger.debug("chroma_doc_triple_added",
                      doc_id=doc_id,
                      sparse_terms=len(sparse_lexicon))

    def add_batch(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        contents: List[str],
        metadatas: Optional[List[Dict]] = None,
    ) -> None:
        """批量添加文档"""
        if not ids:
            return
        self._collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=contents,
            metadatas=metadatas or [{}] * len(ids),
        )
        logger.info("chroma_batch_added", count=len(ids))

    def query(
        self,
        embedding: List[float],
        k: int = 5,
        where: Optional[Dict] = None,
    ) -> List[Tuple[str, str, float, Dict]]:
        """Dense 相似度检索

        Returns:
            [(doc_id, content, distance, metadata), ...]
        """
        kwargs: Dict[str, Any] = {
            "query_embeddings": [embedding],
            "n_results": k,
            "include": ["documents", "distances", "metadatas"],
        }
        if where:
            kwargs["where"] = where

        results = self._collection.query(**kwargs)

        items = []
        if results and results["ids"] and results["ids"][0]:
            for i, doc_id in enumerate(results["ids"][0]):
                items.append((
                    doc_id,
                    results["documents"][0][i] if results["documents"] else "",
                    results["distances"][0][i] if results["distances"] else 0.0,
                    results["metadatas"][0][i] if results["metadatas"] else {},
                ))
        return items

    def get_collection(self) -> Any:
        """获取底层 ChromaDB collection（供 HybridRetriever 使用）"""
        return self._collection

    def delete_document(self, doc_id: str) -> None:
        """删除文档"""
        self._collection.delete(ids=[doc_id])
        logger.debug("chroma_doc_deleted", doc_id=doc_id)

    def get_document(self, doc_id: str) -> Optional[Tuple[str, Dict]]:
        """获取单个文档"""
        result = self._collection.get(ids=[doc_id], include=["documents", "metadatas"])
        if result and result["ids"]:
            return (
                result["documents"][0] if result["documents"] else "",
                result["metadatas"][0] if result["metadatas"] else {},
            )
        return None

    @property
    def count(self) -> int:
        """集合中的文档数量"""
        return self._collection.count()
