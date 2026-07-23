"""Ingestion Engine 单元测试"""

import pytest
from pathlib import Path

from oak.config import OAKConfig
from oak.core.ingestion import IngestionEngine
from oak.exceptions import IngestionError


@pytest.fixture
def vault_path(tmp_path):
    """创建临时 Vault 目录"""
    vault = tmp_path / "OAK_Vault"
    vault.mkdir()
    (vault / "Inbox").mkdir()
    return vault


@pytest.fixture
def config(vault_path):
    """创建测试配置"""
    return OAKConfig(vault_path=vault_path)


@pytest.fixture
def engine(config):
    """创建摄入引擎"""
    return IngestionEngine(config)


class TestIngestionEngine:
    def test_ingest_markdown(self, engine, tmp_path):
        """测试摄入 Markdown 文件"""
        test_file = tmp_path / "test.md"
        test_file.write_text("# 测试文档\n\n这是一篇测试内容。", encoding="utf-8")

        doc = engine.ingest_file(test_file)

        assert doc.id.startswith("doc-")
        assert doc.title == "测试文档"
        assert "测试内容" in doc.content
        assert doc.source_path == str(test_file)
        assert doc.source_type == "local"
        assert len(doc.tags) >= 1  # 至少有 status/raw

    def test_ingest_txt(self, engine, tmp_path):
        """测试摄入纯文本文件"""
        test_file = tmp_path / "notes.txt"
        test_file.write_text("一些笔记内容\n第二行", encoding="utf-8")

        doc = engine.ingest_file(test_file)

        assert doc.id.startswith("doc-")
        assert "笔记内容" in doc.content

    def test_ingest_nonexistent_file(self, engine, tmp_path):
        """测试摄入不存在的文件"""
        fake_file = tmp_path / "nonexistent.md"

        with pytest.raises(IngestionError, match="File not found"):
            engine.ingest_file(fake_file)

    def test_ingest_duplicate(self, engine, tmp_path):
        """测试重复内容去重"""
        test_file = tmp_path / "original.md"
        test_file.write_text("# 唯一内容\n\n这是独特的内容。", encoding="utf-8")

        # 第一次摄入成功
        doc = engine.ingest_file(test_file)
        assert doc.id.startswith("doc-")

        # 第二次相同内容应失败
        dup_file = tmp_path / "duplicate.md"
        dup_file.write_text("# 唯一内容\n\n这是独特的内容。", encoding="utf-8")

        with pytest.raises(IngestionError, match="Duplicate"):
            engine.ingest_file(dup_file)

    def test_ingest_directory(self, engine, tmp_path):
        """测试摄入整个目录"""
        source_dir = tmp_path / "sources"
        source_dir.mkdir()

        for i in range(3):
            f = source_dir / f"doc_{i}.md"
            f.write_text(f"# 文档 {i}\n\n内容 {i} 独特的文字。", encoding="utf-8")

        docs = engine.ingest_directory(source_dir)

        assert len(docs) == 3
        for doc in docs:
            assert doc.id.startswith("doc-")

    def test_inbox_file_created(self, engine, tmp_path):
        """测试 Inbox 中生成了文件"""
        test_file = tmp_path / "source.md"
        test_file.write_text("# Inbox 测试\n\n检查 Inbox 输出。", encoding="utf-8")

        doc = engine.ingest_file(test_file)

        inbox_files = list(engine.inbox_path.glob("*.md"))
        assert len(inbox_files) >= 1
