"""Vault Manager — 仓库管理器

目录维护、模板渲染、文件名规范化、Obsidian 兼容、冲突解决。
"""

from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from jinja2 import Environment, FileSystemLoader

from oak.config import OAKConfig
from oak.exceptions import VaultError
from oak.models.document import Document
from oak.models.moc import MOC
from oak.models.tag import TagType
from oak.utils.file_utils import (
    atomic_write,
    ensure_directory,
    sanitize_filename,
    write_markdown,
)
from oak.utils.logging import logger


# Vault 标准目录结构
VAULT_DIRS = [
    "Inbox",
    "Sources/Web",
    "Sources/Email",
    "Sources/Local",
    "Digest/Articles",
    "Digest/Papers",
    "Digest/Notes",
    "Digest/Meetings",
    "MOCs",
    "Projects",
    "Daily",
    "Templates",
    "Attachments",
    ".oak",
    ".oak/embeddings",
    ".oak/logs",
]


class VaultManager:
    """Vault 管理器：维护 Obsidian 兼容的知识库"""

    def __init__(self, config: OAKConfig, template_dir: Optional[Path] = None):
        self.config = config
        self.vault_path = config.vault_path

        # Jinja2 模板引擎
        tpl_dir = template_dir or Path(__file__).parent.parent / "templates"
        if tpl_dir.exists():
            self._jinja_env = Environment(
                loader=FileSystemLoader(str(tpl_dir)),
                keep_trailing_newline=True,
            )
        else:
            self._jinja_env = None

    def initialize_vault(self) -> None:
        """初始化 Vault 目录结构"""
        logger.info("vault_initializing", path=str(self.vault_path))
        for d in VAULT_DIRS:
            ensure_directory(self.vault_path / d)
        logger.info("vault_initialized", path=str(self.vault_path))

    def write_document(self, doc: Document, target_dir: Optional[str] = None) -> Path:
        """将文档写入 Vault

        Args:
            doc: Document 对象
            target_dir: 目标子目录（相对于 vault_path），如 "Digest/Articles"

        Returns:
            写入的文件路径
        """
        # 确定目标目录
        if not target_dir:
            target_dir = self._determine_target_dir(doc)

        dir_path = self.vault_path / target_dir
        ensure_directory(dir_path)

        # 规范化文件名
        filename = sanitize_filename(doc.title) + ".md"
        filepath = dir_path / filename

        # 处理文件名冲突
        if filepath.exists():
            filepath = self._resolve_conflict(filepath)

        # 构建 Frontmatter
        frontmatter = self._build_frontmatter(doc)

        # 构建正文（含双向链接）
        body = self._build_body(doc)

        write_markdown(filepath, frontmatter, body)
        logger.info("vault_document_written", path=str(filepath), doc_id=doc.id)
        return filepath

    def write_moc(self, moc: MOC) -> Path:
        """将 MOC 写入 Vault"""
        moc_dir = self.vault_path / "MOCs"
        ensure_directory(moc_dir)

        filename = sanitize_filename(f"auto-{moc.topic_name}") + ".md"
        filepath = moc_dir / filename

        if filepath.exists():
            filepath = self._resolve_conflict(filepath)

        # 构建 MOC Frontmatter
        frontmatter = {
            "tags": ["MOC", "auto-generated"],
            "date": moc.created_at.strftime("%Y-%m-%d"),
            "fermentation_id": moc.fermentation_id,
        }

        # 构建 MOC 正文
        body = self._build_moc_body(moc)

        write_markdown(filepath, frontmatter, body)
        moc.output_path = str(filepath)
        logger.info("vault_moc_written", path=str(filepath), topic=moc.topic_name)
        return filepath

    def write_daily_note(self, content: str, date: Optional[datetime] = None) -> Path:
        """写入每日笔记"""
        date = date or datetime.utcnow()
        daily_dir = self.vault_path / "Daily"
        ensure_directory(daily_dir)

        filename = date.strftime("%Y-%m-%d") + ".md"
        filepath = daily_dir / filename

        frontmatter = {
            "date": date.strftime("%Y-%m-%d"),
            "tags": ["daily"],
        }

        write_markdown(filepath, frontmatter, content)
        logger.info("daily_note_written", path=str(filepath))
        return filepath

    def render_template(self, template_name: str, **kwargs) -> str:
        """渲染 Jinja2 模板"""
        if not self._jinja_env:
            raise VaultError("Template engine not initialized")
        try:
            template = self._jinja_env.get_template(template_name)
            return template.render(**kwargs)
        except Exception as e:
            raise VaultError(f"Template rendering failed: {e}") from e

    def write_fermentation_report(self, report: Dict, report_type: str) -> Path:
        """将发酵报告写入 Vault

        Args:
            report: 发酵报告数据
            report_type: 报告类型 (weekly/monthly)

        Returns:
            写入的文件路径
        """
        now = datetime.utcnow()
        moc_dir = self.vault_path / "MOCs"
        ensure_directory(moc_dir)

        filename = f"auto-fermentation-{report_type}-{now.strftime('%Y%m%d')}.md"
        filepath = moc_dir / filename

        lines = []
        lines.append("---")
        lines.append(f"type: fermentation_report")
        lines.append(f"report_type: {report_type}")
        lines.append(f"date: {now.strftime('%Y-%m-%d')}")
        lines.append(f"tags: [MOC, auto-generated, fermentation-report]")
        lines.append("---")
        lines.append("")
        lines.append(f"# 发酵报告 - {report_type.upper()}")
        lines.append(f"> 自动生成于 {now.strftime('%Y-%m-%d %H:%M')}")
        lines.append("")

        # 总览
        lines.append("## 总览")
        lines.append("")
        if report_type == "weekly":
            lines.append(f"- 总文档数: {report.get('total_docs', 0)}")
            lines.append("")
            lines.append("### Top 10 高分文档")
            for doc_id, title, score in report.get("top_scored", []):
                lines.append(f"- [[{title}]] (评分: {score:.4f})")
            lines.append("")
            lines.append("### 高分孤立文档（缺少连接）")
            for doc_id, title in report.get("isolated_high_score", []):
                lines.append(f"- [[{title}]]")
        elif report_type == "monthly":
            lines.append(f"- 总文档数: {report.get('total_docs', 0)}")
            graph_stats = report.get("graph_stats", {})
            lines.append(f"- 图谱节点: {graph_stats.get('nodes', 0)}")
            lines.append(f"- 图谱边: {graph_stats.get('edges', 0)}")
            lines.append(f"- 实体数: {graph_stats.get('entities', 0)}")
            lines.append("")
            lines.append("### 领域集群分布")
            for domain, info in report.get("cluster_summary", {}).items():
                lines.append(f"- **{domain}**: {info['doc_count']} 篇文档, 平均评分 {info['avg_score']:.4f}")
            lines.append("")
            lines.append("### 热点文档（高连接度）")
            for h in report.get("hotspot_docs", []):
                lines.append(f"- [[{h['title']}]] ({h['links']} 个连接)")
            lines.append("")
            lines.append("### 知识孤岛（高分但零连接）")
            for iso in report.get("isolated_high_score", []):
                lines.append(f"- [[{iso['title']}]] (评分: {iso['score']:.4f})")

        lines.append("")
        lines.append("---")
        lines.append("*本报告由 OAK Fermentation Engine 自动生成。*")

        filepath.write_text("\n".join(lines), encoding="utf-8")
        logger.info("fermentation_report_written", path=str(filepath), type=report_type)
        return filepath

    def get_vault_stats(self) -> Dict:
        """获取 Vault 统计信息"""
        stats = {"vault_path": str(self.vault_path)}

        for d in ["Inbox", "Digest", "MOCs", "Projects", "Daily"]:
            dir_path = self.vault_path / d
            if dir_path.exists():
                count = len(list(dir_path.rglob("*.md")))
                stats[d.lower()] = count
            else:
                stats[d.lower()] = 0

        return stats

    def _build_frontmatter(self, doc: Document) -> dict:
        """构建 Obsidian 兼容的 Frontmatter"""
        fm = {
            "id": doc.id,
            "title": doc.title,
            "date": doc.ingestion_time.strftime("%Y-%m-%d"),
            "tags": [t.full_name for t in doc.tags],
            "fermentation_score": doc.fermentation_score,
        }
        if doc.source_path:
            fm["source_path"] = doc.source_path
        if doc.summary:
            fm["summary"] = doc.summary[:200]
        if doc.entities:
            fm["entities"] = [e.name for e in doc.entities[:10]]
        return fm

    def _build_body(self, doc: Document) -> str:
        """构建正文，包含双向链接"""
        parts = [f"# {doc.title}\n"]

        if doc.summary:
            parts.append(f"> {doc.summary}\n")

        parts.append(doc.content)

        # 添加双向链接
        if doc.outgoing_links:
            parts.append("\n## 相关链接\n")
            for link in doc.outgoing_links:
                parts.append(f"- [[{link}]]\n")

        # 标签区
        tag_strs = [f"#{t.full_name}" for t in doc.tags if t.category in (TagType.TYPE, TagType.DOMAIN)]
        if tag_strs:
            parts.append("\n---\n")
            parts.append(" ".join(tag_strs) + "\n")

        return "\n".join(parts)

    def _build_moc_body(self, moc: MOC) -> str:
        """构建 MOC 正文"""
        lines = [
            f"# MOC: {moc.topic_name}\n",
            f"> {moc.topic_definition}\n",
            "",
            "## 核心节点",
        ]

        for node in moc.nodes:
            if node.is_core:
                desc = f" — {node.description}" if node.description else ""
                lines.append(f"- [[{node.title}]]{desc}")

        if moc.relations:
            lines.append("")
            lines.append("## 关联发现")
            for rel in moc.relations:
                lines.append(f"- [[{rel.doc_a_id}]] ↔ [[{rel.doc_b_id}]]: {rel.reason}")

        if moc.orphan_doc_ids:
            lines.append("")
            lines.append("## 待发酵")
            for oid in moc.orphan_doc_ids:
                lines.append(f"- [[{oid}]]（仅出现 1 次，等待更多关联）")

        if moc.action_items:
            lines.append("")
            lines.append("## 行动项")
            for item in moc.action_items:
                lines.append(f"- [ ] {item}")

        lines.append("")
        lines.append("---")
        lines.append("*本 MOC 由 OAK Fermentation Engine 自动生成，可人工修订。*")

        return "\n".join(lines)

    def _determine_target_dir(self, doc: Document) -> str:
        """根据标签推断目标目录"""
        type_tag = next((t for t in doc.tags if t.category == TagType.TYPE), None)
        if type_tag:
            mapping = {
                "article": "Digest/Articles",
                "paper": "Digest/Papers",
                "note": "Digest/Notes",
                "meeting": "Digest/Meetings",
            }
            return mapping.get(type_tag.name, "Digest/Notes")
        return "Digest/Notes"

    def _resolve_conflict(self, filepath: Path) -> Path:
        """文件名冲突解决：添加时间戳后缀"""
        stem = filepath.stem
        suffix = filepath.suffix
        parent = filepath.parent
        timestamp = datetime.utcnow().strftime("%H%M%S")
        new_path = parent / f"{stem}_{timestamp}{suffix}"
        logger.debug("vault_conflict_resolved", original=str(filepath), resolved=str(new_path))
        return new_path
