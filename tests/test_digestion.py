"""Digestion Engine 单元测试"""

import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from oak.config import OAKConfig
from oak.core.digestion import DigestionEngine
from oak.graph.entity_graph import EntityGraph
from oak.models.document import Document, Entity
from oak.models.tag import Tag, TagType
from oak.vector.chroma_store import ChromaStore
from oak.vector.embedder import Embedder


@pytest.fixture
def mock_llm_router():
    """模拟 LLM 路由器"""
    router = MagicMock()
    router.generate = AsyncMock(return_value='{"summary": "测试摘要", "entities": ["Python", "OAK"], "value_proposition": "测试价值", "key_decisions": []}')
    return router


@pytest.fixture
def mock_embedder():
    """模拟嵌入器"""
    embedder = MagicMock(spec=Embedder)
    embedder.embed_text = AsyncMock(return_value=[0.1] * 768)
    return embedder


@pytest.fixture
def mock_chroma(tmp_path):
    """模拟 ChromaDB"""
    store = MagicMock(spec=ChromaStore)
    store.add_document = MagicMock()
    return store


@pytest.fixture
def entity_graph():
    """实体图谱"""
    return EntityGraph()


@pytest.fixture
def config(tmp_path):
    """测试配置"""
    return OAKConfig(vault_path=tmp_path / "vault")


@pytest.fixture
def engine(config, mock_llm_router, mock_embedder, mock_chroma, entity_graph):
    """消化引擎"""
    return DigestionEngine(
        config=config,
        llm_router=mock_llm_router,
        embedder=mock_embedder,
        chroma_store=mock_chroma,
        entity_graph=entity_graph,
    )


class TestDigestionEngine:
    @pytest.mark.asyncio
    async def test_digest_basic(self, engine):
        """测试基本消化流程"""
        doc = Document(
            title="Python 编程笔记",
            content="这是一篇关于 Python 编程的笔记。包含了 OAK Agent 的实现细节。",
        )

        result = await engine.digest(doc)

        assert result.summary != ""
        assert len(result.tags) > 0
        assert len(result.chunks) > 0
        # 验证 LLM 被调用
        engine.llm.generate.assert_called()

    @pytest.mark.asyncio
    async def test_digest_tag_inference(self, engine):
        """测试标签推断"""
        doc = Document(
            title="陶粒墙板结构设计",
            content="本文讨论了陶粒墙板在建筑结构中的应用，涉及技术方案和材料选型。",
        )

        result = await engine.digest(doc)

        tag_names = [t.name for t in result.tags]
        # 应该有 status/digested 标签
        assert "digested" in tag_names

    @pytest.mark.asyncio
    async def test_digest_stores_in_chroma(self, engine, mock_chroma):
        """测试消化后存入向量库"""
        doc = Document(
            title="测试文档",
            content="测试内容，用于验证向量库存储。",
        )

        await engine.digest(doc)

        mock_chroma.add_document.assert_called_once()

    @pytest.mark.asyncio
    async def test_digest_updates_entity_graph(self, engine, entity_graph):
        """测试消化后更新实体图谱"""
        doc = Document(
            title="实体测试",
            content="包含 Python 和 OAK 的内容。",
        )

        result = await engine.digest(doc)

        # 实体图谱应该有更新
        assert entity_graph.document_count >= 1

    @pytest.mark.asyncio
    async def test_digest_batch(self, engine):
        """测试批量消化"""
        docs = [
            Document(title=f"文档 {i}", content=f"独特的内容 {i}，用于批量消化测试。")
            for i in range(3)
        ]

        results = await engine.digest_batch(docs)

        assert len(results) == 3

    def test_rule_based_tags(self, engine):
        """测试基于规则的标签推断"""
        doc = Document(
            title="Python 架构设计文档",
            content="本文讨论了软件架构设计中的代码模式和最佳实践。",
        )

        tags = engine._rule_based_tags(doc)

        # 应该推断出一些标签
        assert len(tags) > 0
