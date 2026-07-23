"""FileOrganizer — 文件分类归档器

根据 LLM 消化后提取的标签，自动将文件分类移动到 D:\AG_docs 下的分类文件夹。

目录结构：
    D:\AG_docs\
    ├── tech\            技术
    │   ├── articles\
    │   ├── notes\
    │   └── papers\
    ├── biz\             商业
    ├── design\          设计
    ├── research\        研究
    ├── personal\        个人
    ├── project\         项目
    └── unclassified\    未分类
"""

import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from oak.config import OAKConfig
from oak.models.document import Document
from oak.models.tag import Tag, TagType
from oak.utils.file_utils import ensure_directory, sanitize_filename
from oak.utils.logging import logger


# 领域 → 中文目录名映射
DOMAIN_DIR_NAMES: Dict[str, str] = {
    "tech": "技术",
    "biz": "商业",
    "design": "设计",
    "research": "研究",
    "personal": "个人",
    "project": "项目",
}

# 类型 → 子目录名映射
TYPE_DIR_NAMES: Dict[str, str] = {
    "article": "文章",
    "paper": "论文",
    "note": "笔记",
    "meeting": "会议",
    "idea": "灵感",
    "reference": "参考",
}

# 文件扩展名白名单（允许归档的文本类文件）
ARCHIVABLE_EXTENSIONS = {
    ".md", ".txt", ".markdown", ".text",
    ".docx", ".pdf", ".html", ".htm",
    ".csv", ".json", ".yaml", ".yml",
    ".rst", ".org", ".wiki",
}


class FileOrganizer:
    """文件分类归档器

    用法:
        organizer = FileOrganizer(config)
        result = organizer.organize(doc, source_path)
    """

    def __init__(self, config: OAKConfig):
        self.config = config
        self.docs_root = Path("D:/AG_docs")
        self._stats: Dict[str, int] = {
            "classified": 0,
            "moved": 0,
            "copied": 0,
            "skipped": 0,
            "errors": 0,
        }

    def classify(self, doc: Document) -> Tuple[str, str]:
        """根据文档标签确定分类

        Returns:
            (domain_dir, type_dir) 如 ("技术", "文章") 或 ("unclassified", "")
        """
        # 提取领域标签
        domain_tag = next(
            (t for t in doc.tags if t.category == TagType.DOMAIN),
            None,
        )
        # 提取类型标签
        type_tag = next(
            (t for t in doc.tags if t.category == TagType.TYPE),
            None,
        )

        # 确定领域目录
        if domain_tag and domain_tag.name in DOMAIN_DIR_NAMES:
            domain_dir = DOMAIN_DIR_NAMES[domain_tag.name]
        else:
            domain_dir = "未分类"

        # 确定类型子目录
        if type_tag and type_tag.name in TYPE_DIR_NAMES:
            type_dir = TYPE_DIR_NAMES[type_tag.name]
        else:
            type_dir = ""

        return domain_dir, type_dir

    def organize(
        self,
        doc: Document,
        source_path: Optional[Path] = None,
        mode: str = "copy",
    ) -> Optional[Path]:
        """将文档分类归档到 D:\AG_docs

        Args:
            doc: 已消化的 Document
            source_path: 原始文件路径（用于移动/复制原始文件）
            mode: "copy" 复制 | "move" 移动 | "write" 仅写入处理后的 md

        Returns:
            归档后的文件路径，失败返回 None
        """
        try:
            domain_dir, type_dir = self.classify(doc)

            # 构建目标目录
            target_dir = self.docs_root / domain_dir
            if type_dir:
                target_dir = target_dir / type_dir
            ensure_directory(target_dir)

            # 构建目标文件名
            filename = sanitize_filename(doc.title) + ".md"
            target_path = target_dir / filename

            # 文件名冲突处理
            if target_path.exists():
                target_path = self._resolve_conflict(target_path)

            if mode == "move" and source_path and source_path.exists():
                # 移动原始文件
                shutil.move(str(source_path), str(target_path))
                self._stats["moved"] += 1
                logger.info("organizer_file_moved",
                            src=str(source_path), dst=str(target_path))

            elif mode == "copy" and source_path and source_path.exists():
                # 复制原始文件
                shutil.copy2(str(source_path), str(target_path))
                self._stats["copied"] += 1
                logger.info("organizer_file_copied",
                            src=str(source_path), dst=str(target_path))

            else:
                # 写入处理后的 Markdown
                content = self._build_organized_markdown(doc)
                target_path.write_text(content, encoding="utf-8")
                self._stats["copied"] += 1
                logger.info("organizer_markdown_written", dst=str(target_path))

            self._stats["classified"] += 1
            return target_path

        except Exception as e:
            self._stats["errors"] += 1
            logger.error("organizer_classify_error",
                         doc_id=doc.id, error=str(e))
            return None

    def organize_batch(
        self,
        docs: List[Document],
        source_paths: Optional[Dict[str, Path]] = None,
        mode: str = "copy",
    ) -> Dict[str, Path]:
        """批量分类归档

        Args:
            docs: 已消化的 Document 列表
            source_paths: {doc_id: 原始文件路径}
            mode: "copy" | "move" | "write"

        Returns:
            {doc_id: 归档路径}
        """
        results: Dict[str, Path] = {}
        source_paths = source_paths or {}

        for doc in docs:
            src = source_paths.get(doc.id)
            path = self.organize(doc, source_path=src, mode=mode)
            if path:
                results[doc.id] = path

        logger.info("organizer_batch_complete",
                     total=len(docs),
                     classified=len(results),
                     errors=len(docs) - len(results))
        return results

    def scan_and_organize(
        self,
        scan_paths: List[Path],
        mode: str = "copy",
        recursive: bool = True,
        extensions: Optional[set] = None,
    ) -> Dict[str, int]:
        """扫描目录 → 对每个文件做基础分类归档（不需要 LLM）

        仅根据文件扩展名和文件名关键词做规则分类，
        适合快速粗分类。精确分类请用 pipeline 的完整消化流程。

        Returns:
            统计信息
        """
        exts = extensions or ARCHIVABLE_EXTENSIONS
        stats = {"scanned": 0, "classified": 0, "errors": 0}

        for scan_path in scan_paths:
            if not scan_path.exists():
                continue

            files = list(scan_path.rglob("*")) if recursive else list(scan_path.glob("*"))
            files = [f for f in files if f.is_file() and f.suffix.lower() in exts]
            stats["scanned"] += len(files)

            for filepath in files:
                try:
                    domain_dir = self._rule_classify_domain(filepath)
                    target_dir = self.docs_root / domain_dir
                    ensure_directory(target_dir)

                    target_path = target_dir / filepath.name
                    if target_path.exists():
                        target_path = self._resolve_conflict(target_path)

                    if mode == "move":
                        shutil.move(str(filepath), str(target_path))
                    else:
                        shutil.copy2(str(filepath), str(target_path))

                    stats["classified"] += 1
                    logger.debug("organizer_rule_classified",
                                 src=str(filepath), dst=str(target_path))

                except Exception as e:
                    stats["errors"] += 1
                    logger.warning("organizer_file_error",
                                   file=str(filepath), error=str(e))

        logger.info("organizer_scan_complete", **stats)
        return stats

    def _rule_classify_domain(self, filepath: Path) -> str:
        """基于文件名/路径关键词的规则分类"""
        text = (filepath.stem + " " + str(filepath.parent)).lower()

        rules = {
            "技术": ["代码", "编程", "python", "java", "api", "架构", "软件",
                     "tech", "code", "debug", "框架", "数据库", "sql", "git"],
            "商业": ["商业", "市场", "运营", "管理", "business", "营销", "财务",
                     "投资", "创业", "产品"],
            "设计": ["设计", "ui", "ux", "建筑", "美学", "design", "figma",
                     "配色", "排版"],
            "研究": ["研究", "实验", "数据", "分析", "research", "论文",
                     "学术", "实验报告"],
            "项目": ["项目", "方案", "计划", "project", "里程碑", "需求",
                     "sprint", "排期"],
            "个人": ["日记", "随笔", "想法", "灵感", "个人", "diary",
                     "journal", "todo"],
        }

        for domain, keywords in rules.items():
            if any(kw in text for kw in keywords):
                return domain

        return "未分类"

    def _build_organized_markdown(self, doc: Document) -> str:
        """构建归档 Markdown 文件内容"""
        lines = []

        # Frontmatter
        lines.append("---")
        lines.append(f"id: {doc.id}")
        lines.append(f"title: {doc.title}")
        lines.append(f"date: {doc.ingestion_time.strftime('%Y-%m-%d')}")

        # 标签
        tags = [t.full_name for t in doc.tags]
        if tags:
            lines.append("tags:")
            for t in tags:
                lines.append(f"  - {t}")

        if doc.source_path:
            lines.append(f"source: {doc.source_path}")
        lines.append(f"classified_at: {datetime.utcnow().strftime('%Y-%m-%d %H:%M')}")
        lines.append("---")
        lines.append("")

        # 标题
        lines.append(f"# {doc.title}")
        lines.append("")

        # 摘要
        if doc.summary:
            lines.append(f"> {doc.summary}")
            lines.append("")

        # 正文
        lines.append(doc.content)

        # 实体列表
        if doc.entities:
            lines.append("")
            lines.append("## 关键实体")
            for e in doc.entities[:10]:
                lines.append(f"- {e.name} ({e.entity_type})")

        # 相关链接
        if doc.outgoing_links:
            lines.append("")
            lines.append("## 相关链接")
            for link in doc.outgoing_links:
                lines.append(f"- [[{link}]]")

        lines.append("")
        return "\n".join(lines)

    def _resolve_conflict(self, filepath: Path) -> Path:
        """文件名冲突解决"""
        stem = filepath.stem
        suffix = filepath.suffix
        parent = filepath.parent
        timestamp = datetime.utcnow().strftime("%H%M%S")
        new_path = parent / f"{stem}_{timestamp}{suffix}"
        return new_path

    @property
    def stats(self) -> Dict[str, int]:
        return self._stats.copy()

    def get_folder_structure(self) -> Dict[str, int]:
        """获取 D:\AG_docs 当前目录结构和文件数"""
        result = {}
        if not self.docs_root.exists():
            return result

        for domain_dir in sorted(self.docs_root.iterdir()):
            if not domain_dir.is_dir():
                continue
            count = len(list(domain_dir.rglob("*")))
            result[domain_dir.name] = count

            for sub_dir in sorted(domain_dir.iterdir()):
                if sub_dir.is_dir():
                    sub_count = len(list(sub_dir.rglob("*")))
                    result[f"  {sub_dir.name}"] = sub_count

        return result
