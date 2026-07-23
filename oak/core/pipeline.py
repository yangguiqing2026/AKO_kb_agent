"""自动处理管线 — 扫描 → 摄入 → 消化 → 写 Vault → 入知识库

完整管线：
1. 扫描指定目录/全盘，发现文本文件
2. 摄入到 Inbox（去重）
3. 消化：LLM 摘要 + 实体提取 + 标签推断 + 三向量嵌入
4. 写入 Obsidian Vault（Frontmatter + 双向链接）
5. 存入 ChromaDB 知识库（三向量 metadata）
"""

import asyncio
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set

from oak.config import OAKConfig
from oak.core.digestion import DigestionEngine
from oak.core.fermentation import FermentationEngine
from oak.core.ingestion import IngestionEngine
from oak.core.organizer import FileOrganizer
from oak.core.vault import VaultManager
from oak.exceptions import IngestionError, OAKError
from oak.graph.entity_graph import EntityGraph
from oak.llm.prompts import PromptRegistry
from oak.llm.router import LLMRouter
from oak.models.document import Document
from oak.utils.logging import logger
from oak.vector.chroma_store import ChromaStore
from oak.vector.embedder import Embedder


# 默认扫描的文件扩展名
DEFAULT_SCAN_EXTENSIONS = {
    ".md", ".pdf", ".docx", ".pptx",
}

# 默认排除的目录
DEFAULT_EXCLUDE_DIRS = {
    ".git", ".svn", ".hg", "__pycache__", ".venv", "venv",
    "node_modules", ".tox", ".mypy_cache", ".pytest_cache",
    "dist", "build", ".oak", ".obsidian",
}


class AutoPipeline:
    """自动处理管线

    用法:
        pipeline = AutoPipeline(config)
        await pipeline.scan_and_process(Path("D:/Documents"))
    """

    def __init__(self, config: OAKConfig):
        self.config = config
        self.vault_path = config.vault_path

        # 初始化各组件
        self.ingestion = IngestionEngine(config)
        self.vault = VaultManager(config)

        # LLM & 向量
        prompt_dir = Path(__file__).parent.parent / "prompts"
        prompt_registry = PromptRegistry(prompt_dir)
        self.llm_router = LLMRouter(config, prompt_registry)
        self.embedder = Embedder(model=config.digestion.embedding_model)
        self.chroma = ChromaStore(
            persist_dir=config.vault_path / ".oak" / "embeddings",
            collection_name="oak_documents",
        )
        self.entity_graph = EntityGraph()

        # 消化引擎
        self.digestion = DigestionEngine(
            config=config,
            llm_router=self.llm_router,
            embedder=self.embedder,
            chroma_store=self.chroma,
            entity_graph=self.entity_graph,
        )

        # 发酵引擎
        self.fermentation = FermentationEngine(
            config=config,
            llm_router=self.llm_router,
            embedder=self.embedder,
            chroma_store=self.chroma,
            entity_graph=self.entity_graph,
        )

        # 分类归档器
        self.organizer = FileOrganizer(config)

        # 统计
        self._stats: Dict[str, int] = {
            "scanned": 0,
            "ingested": 0,
            "digested": 0,
            "written_vault": 0,
            "stored_kb": 0,
            "organized": 0,
            "skipped_dup": 0,
            "skipped_error": 0,
        }

    async def scan_and_process(
        self,
        scan_paths: List[Path],
        extensions: Optional[Set[str]] = None,
        exclude_dirs: Optional[Set[str]] = None,
        recursive: bool = True,
        dry_run: bool = False,
    ) -> Dict[str, int]:
        """扫描目录并处理所有文本文件

        Args:
            scan_paths: 要扫描的目录列表
            extensions: 文件扩展名过滤（默认全部文本格式）
            exclude_dirs: 排除的目录名
            recursive: 是否递归扫描
            dry_run: 仅扫描不处理

        Returns:
            统计信息字典
        """
        exts = extensions or DEFAULT_SCAN_EXTENSIONS
        excludes = exclude_dirs or DEFAULT_EXCLUDE_DIRS

        logger.info("pipeline_scan_start",
                     paths=[str(p) for p in scan_paths],
                     extensions=sorted(exts))

        # 1. 扫描发现文件
        discovered = self._scan_files(scan_paths, exts, excludes, recursive)
        self._stats["scanned"] = len(discovered)
        logger.info("pipeline_scan_complete", files_found=len(discovered))

        if dry_run:
            logger.info("pipeline_dry_run", files=len(discovered))
            return self._stats

        # 2. 逐个处理
        for i, filepath in enumerate(discovered):
            logger.info("pipeline_processing", index=i + 1, total=len(discovered), file=str(filepath))
            try:
                await self._process_single(filepath)
            except Exception as e:
                logger.warning("pipeline_file_error", file=str(filepath), error=str(e))
                self._stats["skipped_error"] += 1

        logger.info("pipeline_complete", **self._stats)
        return self._stats

    async def _process_single(self, filepath: Path) -> None:
        """处理单个文件的完整管线"""

        # Step 1: 摄入
        try:
            doc = self.ingestion.ingest_file(filepath)
            self._stats["ingested"] += 1
        except IngestionError as e:
            if "Duplicate" in str(e):
                self._stats["skipped_dup"] += 1
                logger.debug("pipeline_duplicate", file=str(filepath))
                return
            raise

        # Step 2: 消化（LLM 分析 + 三向量嵌入）
        doc = await self.digestion.digest(doc)
        self._stats["digested"] += 1

        # Step 3: 写入 Obsidian Vault
        vault_filepath = self.vault.write_document(doc)
        self._stats["written_vault"] += 1
        logger.info("pipeline_vault_written", doc_id=doc.id, vault_path=str(vault_filepath))

        # Step 4: 已在 digestion 中存入 ChromaDB
        self._stats["stored_kb"] += 1

        # Step 5: 微发酵（生成即时关联建议）
        try:
            suggestions = await self.fermentation.micro_ferment(doc)
            if suggestions:
                # 将关联建议添加到文档的 outgoing_links
                for s in suggestions:
                    neighbor_title = s.get("doc_b", "")
                    if neighbor_title and neighbor_title not in doc.outgoing_links:
                        doc.outgoing_links.append(neighbor_title)
                logger.info("pipeline_micro_fermented", doc_id=doc.id, links=len(suggestions))
        except Exception as e:
            logger.warning("pipeline_micro_ferment_failed", doc_id=doc.id, error=str(e))

        # Step 6: 分类归档到 D:\AG_docs
        organized_path = self.organizer.organize(doc, source_path=filepath, mode="copy")
        if organized_path:
            self._stats["organized"] += 1
            logger.info("pipeline_organized", doc_id=doc.id, dst=str(organized_path))

    def _scan_files(
        self,
        paths: List[Path],
        extensions: Set[str],
        exclude_dirs: Set[str],
        recursive: bool,
    ) -> List[Path]:
        """扫描目录发现文本文件"""
        discovered: List[Path] = []

        for scan_path in paths:
            if not scan_path.exists():
                logger.warning("scan_path_not_found", path=str(scan_path))
                continue

            if scan_path.is_file():
                if scan_path.suffix.lower() in extensions:
                    discovered.append(scan_path)
                continue

            # 目录扫描
            pattern = "**/*" if recursive else "*"
            for f in scan_path.glob(pattern):
                if not f.is_file():
                    continue
                if f.suffix.lower() not in extensions:
                    continue
                # 排除特定目录
                parts = f.relative_to(scan_path).parts
                if any(part in exclude_dirs for part in parts):
                    continue
                discovered.append(f)

        # 去重（按绝对路径）
        seen: Set[str] = set()
        unique: List[Path] = []
        for f in discovered:
            abs_path = str(f.resolve())
            if abs_path not in seen:
                seen.add(abs_path)
                unique.append(f)

        return sorted(unique)

    @property
    def stats(self) -> Dict[str, int]:
        """当前统计"""
        return self._stats.copy()

    def reset_stats(self) -> None:
        """重置统计"""
        for key in self._stats:
            self._stats[key] = 0


class ScheduledPipeline:
    """定时扫描管线

    在 AutoPipeline 基础上增加定时扫描能力。
    """

    def __init__(self, config: OAKConfig, scan_paths: List[Path]):
        self.pipeline = AutoPipeline(config)
        self.scan_paths = scan_paths
        self._running = False

    async def run_once(self) -> Dict[str, int]:
        """执行一次完整扫描处理"""
        self.pipeline.reset_stats()
        return await self.pipeline.scan_and_process(self.scan_paths)

    async def run_loop(self, interval_seconds: int = 3600) -> None:
        """循环扫描

        Args:
            interval_seconds: 扫描间隔（秒），默认 1 小时
        """
        self._running = True
        logger.info("scheduled_pipeline_start",
                     interval=interval_seconds,
                     paths=[str(p) for p in self.scan_paths])

        while self._running:
            try:
                stats = await self.run_once()
                logger.info("scheduled_pipeline_cycle_complete", **stats)
            except Exception as e:
                logger.error("scheduled_pipeline_cycle_error", error=str(e))

            # 等待下一轮
            for _ in range(interval_seconds):
                if not self._running:
                    break
                await asyncio.sleep(1)

    def stop(self) -> None:
        """停止循环"""
        self._running = False
        logger.info("scheduled_pipeline_stopped")
