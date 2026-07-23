"""Vault Manager 单元测试"""

import pytest
from pathlib import Path

from oak.config import OAKConfig
from oak.core.vault import VaultManager, VAULT_DIRS
from oak.models.document import Document
from oak.models.moc import MOC, MOCNode
from oak.models.tag import Tag, TagType


@pytest.fixture
def vault_path(tmp_path):
    """临时 Vault 目录"""
    return tmp_path / "OAK_Vault"


@pytest.fixture
def config(vault_path):
    """测试配置"""
    return OAKConfig(vault_path=vault_path)


@pytest.fixture
def vault(config):
    """Vault 管理器"""
    return VaultManager(config)


class TestVaultManager:
    def test_initialize_vault(self, vault, vault_path):
        """测试 Vault 目录初始化"""
        vault.initialize_vault()

        for d in VAULT_DIRS:
            assert (vault_path / d).exists(), f"目录 {d} 未创建"

    def test_write_document(self, vault, vault_path):
        """测试写入文档"""
        vault.initialize_vault()

        doc = Document(
            title="测试笔记",
            content="这是测试内容。",
            summary="测试摘要",
            tags=[
                Tag(name="note", category=TagType.TYPE, confidence=0.9, source="rule"),
                Tag(name="tech", category=TagType.DOMAIN, confidence=0.8, source="rule"),
            ],
        )

        filepath = vault.write_document(doc)

        assert filepath.exists()
        assert filepath.suffix == ".md"
        content = filepath.read_text(encoding="utf-8")
        assert "测试笔记" in content

    def test_write_document_to_specific_dir(self, vault, vault_path):
        """测试写入到指定目录"""
        vault.initialize_vault()

        doc = Document(
            title="会议记录",
            content="会议纪要内容。",
            tags=[Tag(name="meeting", category=TagType.TYPE, confidence=0.9, source="rule")],
        )

        filepath = vault.write_document(doc, target_dir="Digest/Meetings")

        assert "Digest/Meetings" in str(filepath)
        assert filepath.exists()

    def test_write_moc(self, vault, vault_path):
        """测试写入 MOC"""
        vault.initialize_vault()

        moc = MOC(
            fermentation_id="fc-20260620-001",
            topic_name="测试主题",
            topic_definition="这是一个测试 MOC",
            nodes=[
                MOCNode(doc_id="doc-001", title="节点1", is_core=True),
                MOCNode(doc_id="doc-002", title="节点2", is_core=True),
            ],
        )

        filepath = vault.write_moc(moc)

        assert filepath.exists()
        content = filepath.read_text(encoding="utf-8")
        assert "MOC: 测试主题" in content
        assert "[[节点1]]" in content
        assert "[[节点2]]" in content

    def test_write_daily_note(self, vault, vault_path):
        """测试写入每日笔记"""
        vault.initialize_vault()

        filepath = vault.write_daily_note("# 今日笔记\n\n今天完成了 OAK Agent 开发。")

        assert filepath.exists()
        assert filepath.name.endswith(".md")

    def test_filename_sanitization(self, vault, vault_path):
        """测试文件名规范化"""
        vault.initialize_vault()

        doc = Document(
            title='测试: 特殊字符/文件名*测试',
            content="内容。",
        )

        filepath = vault.write_document(doc)

        assert filepath.exists()
        # 文件名不应包含特殊字符
        assert ":" not in filepath.stem
        assert "/" not in filepath.stem
        assert "*" not in filepath.stem

    def test_filename_conflict_resolution(self, vault, vault_path):
        """测试文件名冲突解决"""
        vault.initialize_vault()

        doc1 = Document(title="同名文档", content="内容1")
        doc2 = Document(title="同名文档", content="内容2")

        path1 = vault.write_document(doc1)
        path2 = vault.write_document(doc2)

        assert path1.exists()
        assert path2.exists()
        assert path1 != path2

    def test_get_vault_stats(self, vault, vault_path):
        """测试 Vault 统计"""
        vault.initialize_vault()

        # 写入几个文档
        for i in range(3):
            doc = Document(title=f"文档{i}", content=f"内容{i}")
            vault.write_document(doc)

        stats = vault.get_vault_stats()

        assert "vault_path" in stats
        assert "digest" in stats

    def test_frontmatter_obsidian_compatible(self, vault, vault_path):
        """测试 Frontmatter 的 Obsidian 兼容性"""
        vault.initialize_vault()

        doc = Document(
            title="兼容性测试",
            content="测试内容。",
            tags=[Tag(name="article", category=TagType.TYPE, confidence=0.9, source="rule")],
        )

        filepath = vault.write_document(doc)
        content = filepath.read_text(encoding="utf-8")

        # 必须有标准 YAML Frontmatter
        assert content.startswith("---")
        assert "title:" in content
        assert "tags:" in content
