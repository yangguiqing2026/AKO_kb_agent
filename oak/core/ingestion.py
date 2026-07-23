"""Ingestion Engine — 摄入引擎

将散落内容统一摄入到 Inbox 暂存区，不做判断。
"""

import re
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Set

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

from oak.config import OAKConfig
from oak.exceptions import IngestionError
from oak.models.document import Document
from oak.models.tag import Tag, TagType
from oak.utils.file_utils import (
    compute_file_hash,
    compute_text_hash,
    ensure_directory,
    read_markdown,
    sanitize_filename,
    write_markdown,
)
from oak.utils.logging import logger
from oak.utils.text_utils import clean_text, extract_title_from_markdown


class IngestionEngine:
    """摄入引擎：监控文件变动 → 摄入到 Inbox"""

    def __init__(self, config: OAKConfig):
        self.config = config
        self.vault_path = config.vault_path
        self.inbox_path = config.vault_path / "Inbox"
        self._known_hashes: Set[str] = set()

        ensure_directory(self.inbox_path)
        self._load_existing_hashes()

    def _load_existing_hashes(self) -> None:
        """加载已有文档的内容哈希，用于去重"""
        if self.inbox_path.exists():
            for f in self.inbox_path.glob("*.md"):
                try:
                    h = compute_file_hash(f)
                    self._known_hashes.add(h)
                except Exception:
                    pass

    def ingest_file(self, source_path: Path) -> Document:
        """摄入单个文件到 Inbox

        Args:
            source_path: 源文件路径

        Returns:
            创建的 Document 对象

        Raises:
            IngestionError: 摄入失败
        """
        logger.info("ingestion_start", file=str(source_path))

        try:
            if not source_path.exists():
                raise IngestionError(f"File not found: {source_path}")

            # 读取内容
            ext = source_path.suffix.lower()
            if ext == ".md":
                frontmatter, body = read_markdown(source_path)
                content = clean_text(body)
                title = frontmatter.get("title", "") or extract_title_from_markdown(body)
            elif ext in (".txt",):
                content = clean_text(source_path.read_text(encoding="utf-8"))
                title = extract_title_from_markdown(content)
            elif ext == ".pdf":
                content = self._extract_pdf_content(source_path)
                title = source_path.stem
            elif ext == ".docx":
                content = self._extract_docx_content(source_path)
                title = source_path.stem
            elif ext == ".pptx":
                content = self._extract_pptx_content(source_path)
                title = source_path.stem
            else:
                # 其他格式暂以文件名作为标题，内容作为路径引用
                content = f"[{source_path.name}]({source_path})"
                title = source_path.stem

            # 去重检查
            content_hash = compute_text_hash(content)
            if content_hash in self._known_hashes:
                logger.info("ingestion_duplicate_skipped", file=str(source_path), hash=content_hash)
                raise IngestionError(f"Duplicate content detected: {source_path}")

            # 生成目标文件名
            now = datetime.now()
            fingerprint = content_hash[:8]
            target_name = f"{now.strftime('%Y-%m-%d_%H%M%S')}_{fingerprint}.md"
            target_path = self.inbox_path / target_name

            # 推断来源类型
            source_type = self._infer_source_type(source_path)

            # 构建 Document
            doc = Document(
                title=title,
                content=content,
                source_path=str(source_path),
                source_type=source_type,
                content_hash=content_hash,
                tags=[
                    Tag(name="raw", category=TagType.STATUS, confidence=1.0, source="rule"),
                    Tag(name=source_type, category=TagType.SOURCE, confidence=1.0, source="rule"),
                ],
            )

            # 写入 Inbox
            frontmatter = {
                "title": doc.title,
                "id": doc.id,
                "source_path": str(source_path),
                "source_type": source_type,
                "ingestion_time": now.isoformat(),
                "content_hash": content_hash,
                "tags": [t.full_name for t in doc.tags],
            }
            write_markdown(target_path, frontmatter, content)

            self._known_hashes.add(content_hash)
            logger.info("ingestion_success", doc_id=doc.id, target=str(target_path))
            return doc

        except IngestionError:
            raise
        except Exception as e:
            logger.error("ingestion_failed", file=str(source_path), error=str(e))
            raise IngestionError(f"Ingestion failed for {source_path}: {e}") from e

    def ingest_directory(self, dir_path: Path, recursive: bool = True) -> List[Document]:
        """摄入目录下所有支持的文件"""
        docs: List[Document] = []
        extensions = set(self.config.ingestion.file_extensions)

        pattern = "**/*" if recursive else "*"
        for f in dir_path.glob(pattern):
            if f.is_file() and f.suffix.lower() in extensions:
                try:
                    doc = self.ingest_file(f)
                    docs.append(doc)
                except IngestionError as e:
                    logger.warning("ingestion_file_skipped", file=str(f), reason=str(e))
                    continue

        logger.info("ingestion_directory_complete", dir=str(dir_path), count=len(docs))
        return docs

    def _infer_source_type(self, source_path: Path) -> str:
        """根据路径推断来源类型"""
        path_str = str(source_path).lower()
        if "web" in path_str or "clip" in path_str or "browser" in path_str:
            return "web"
        elif "email" in path_str or "mail" in path_str:
            return "email"
        else:
            return "local"

    def _extract_pdf_content(self, source_path: Path) -> str:
        """提取 PDF 文件内容"""
        try:
            import PyPDF2
            content_parts = []
            with open(source_path, "rb") as f:
                reader = PyPDF2.PdfReader(f)
                for page in reader.pages[:20]:  # 限制页数避免过大
                    text = page.extract_text()
                    if text:
                        content_parts.append(text)
            content = "\n\n".join(content_parts)
            if not content.strip():
                return f"[PDF 文件无法提取文本内容: {source_path.name}]({source_path})"
            return clean_text(content[:10000])  # 限制长度
        except ImportError:
            logger.warning("pypdf2_not_installed")
            return f"[PDF 文件需要 PyPDF2 库: {source_path.name}]({source_path})"
        except Exception as e:
            logger.warning("pdf_extraction_failed", file=str(source_path), error=str(e))
            return f"[PDF 内容提取失败: {source_path.name}]({source_path})"

    def _extract_docx_content(self, source_path: Path) -> str:
        """提取 DOCX 文件内容"""
        try:
            from docx import Document
            doc = Document(str(source_path))
            content_parts = []
            for para in doc.paragraphs[:100]:  # 限制段落数
                if para.text.strip():
                    content_parts.append(para.text)
            content = "\n\n".join(content_parts)
            if not content.strip():
                return f"[DOCX 文件无文本内容: {source_path.name}]({source_path})"
            return clean_text(content[:10000])
        except ImportError:
            logger.warning("python_docx_not_installed")
            return f"[DOCX 文件需要 python-docx 库: {source_path.name}]({source_path})"
        except Exception as e:
            logger.warning("docx_extraction_failed", file=str(source_path), error=str(e))
            return f"[DOCX 内容提取失败: {source_path.name}]({source_path})"

    def _extract_pptx_content(self, source_path: Path) -> str:
        """提取 PPTX 文件内容"""
        try:
            from pptx import Presentation
            prs = Presentation(str(source_path))
            content_parts = []
            for slide in prs.slides[:30]:  # 限制幻灯片数
                for shape in slide.shapes:
                    if shape.has_text_frame:
                        for paragraph in shape.text_frame.paragraphs:
                            if paragraph.text.strip():
                                content_parts.append(paragraph.text)
            content = "\n".join(content_parts)
            if not content.strip():
                return f"[PPTX 文件无文本内容: {source_path.name}]({source_path})"
            return clean_text(content[:10000])
        except ImportError:
            logger.warning("python_pptx_not_installed")
            return f"[PPTX 文件需要 python-pptx 库: {source_path.name}]({source_path})"
        except Exception as e:
            logger.warning("pptx_extraction_failed", file=str(source_path), error=str(e))
            return f"[PPTX 内容提取失败: {source_path.name}]({source_path})"

    def create_file_watcher(self, callback=None) -> Observer:
        """创建文件监控器

        Args:
            callback: 检测到新文件时的回调函数，接收 (Path) 参数

        Returns:
            watchdog Observer 实例
        """
        engine = self

        class _IngestionHandler(FileSystemEventHandler):
            def on_created(self_, event):
                if event.is_directory:
                    return
                path = Path(event.src_path)
                if path.suffix.lower() in set(engine.config.ingestion.file_extensions):
                    logger.info("file_watcher_detected", file=str(path))
                    try:
                        engine.ingest_file(path)
                        if callback:
                            callback(path)
                    except IngestionError as e:
                        logger.warning("watcher_ingestion_failed", file=str(path), error=str(e))

            def on_modified(self_, event):
                if event.is_directory:
                    return
                path = Path(event.src_path)
                if path.suffix.lower() in set(engine.config.ingestion.file_extensions):
                    logger.info("file_watcher_modified", file=str(path))
                    try:
                        engine.ingest_file(path)
                        if callback:
                            callback(path)
                    except IngestionError as e:
                        logger.warning("watcher_ingestion_failed", file=str(path), error=str(e))

        observer = Observer()
        for monitor_path in self.config.ingestion.monitor_paths:
            if monitor_path.exists():
                observer.schedule(_IngestionHandler(), str(monitor_path), recursive=True)
                logger.info("file_watcher_scheduled", path=str(monitor_path))

        observer.daemon = True
        return observer
