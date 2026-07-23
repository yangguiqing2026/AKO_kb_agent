"""OAK Agent CLI — 基于 Typer 的命令行接口"""

import asyncio
from pathlib import Path
from typing import Optional

import typer

from oak.config import OAKConfig
from oak.models.document import Document
from oak.utils.logging import logger, setup_logging

app = typer.Typer(
    name="oak",
    help="OAK Agent — Obsidian Auto-Knowledge Agent\n知识发酵系统，让知识自行生长。",
    add_completion=False,
)


def _load_recent_docs(chroma, vault) -> list:
    """从 Vault Digest 目录加载近期文档"""
    from datetime import datetime, timedelta
    docs = []
    digest_dir = vault.vault_path / "Digest"
    if not digest_dir.exists():
        return docs
    cutoff = datetime.utcnow() - timedelta(days=1)
    for md_file in digest_dir.rglob("*.md"):
        if md_file.stat().st_mtime > cutoff.timestamp():
            try:
                content = md_file.read_text(encoding="utf-8")
                # 简单解析 Frontmatter
                title = md_file.stem
                if content.startswith("---"):
                    parts = content.split("---", 2)
                    if len(parts) >= 3:
                        body = parts[2].strip()
                    else:
                        body = content
                else:
                    body = content
                from datetime import datetime as dt
                doc = Document(
                    title=title,
                    content=body,
                    modified_time=dt.fromtimestamp(md_file.stat().st_mtime),
                )
                docs.append(doc)
            except Exception:
                continue
    return docs


def _load_all_docs(chroma, vault) -> list:
    """从 Vault 加载全部文档"""
    docs = []
    digest_dir = vault.vault_path / "Digest"
    if not digest_dir.exists():
        return docs
    for md_file in digest_dir.rglob("*.md"):
        try:
            content = md_file.read_text(encoding="utf-8")
            title = md_file.stem
            if content.startswith("---"):
                parts = content.split("---", 2)
                if len(parts) >= 3:
                    body = parts[2].strip()
                else:
                    body = content
            else:
                body = content
            from datetime import datetime as dt
            doc = Document(
                title=title,
                content=body,
                modified_time=dt.fromtimestamp(md_file.stat().st_mtime),
            )
            docs.append(doc)
        except Exception:
            continue
    return docs


def _load_config(config_path: Optional[Path] = None) -> OAKConfig:
    """加载配置"""
    if config_path:
        return OAKConfig.from_yaml(config_path)
    # 尝试默认路径
    for default in [Path(".oakrc.yaml"), Path.home() / ".oakrc.yaml"]:
        if default.exists():
            return OAKConfig.from_yaml(default)
    return OAKConfig()


@app.command()
def init(
    path: Optional[Path] = typer.Option(None, "--path", "-p", help="Vault 路径"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="配置文件路径"),
):
    """初始化 OAK Vault"""
    cfg = _load_config(config)
    if path:
        cfg = cfg.model_copy(update={"vault_path": path})

    setup_logging(cfg.logging.level)
    logger.info("oak_init_start", path=str(cfg.vault_path))

    from oak.core.vault import VaultManager
    vault = VaultManager(cfg)
    vault.initialize_vault()

    typer.echo(f"OAK Vault 已初始化: {cfg.vault_path}")


@app.command()
def ingest(
    source: Path = typer.Argument(..., help="要摄入的源文件或目录"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="配置文件路径"),
):
    """手动触发摄入"""
    cfg = _load_config(config)
    setup_logging(cfg.logging.level)

    from oak.core.ingestion import IngestionEngine
    engine = IngestionEngine(cfg)

    if source.is_file():
        doc = engine.ingest_file(source)
        typer.echo(f"已摄入: {doc.title} (id={doc.id})")
    elif source.is_dir():
        docs = engine.ingest_directory(source)
        typer.echo(f"已摄入 {len(docs)} 个文档")
    else:
        typer.echo(f"路径不存在: {source}", err=True)
        raise typer.Exit(1)


@app.command()
def digest(
    inbox: bool = typer.Option(False, "--inbox", help="消化 Inbox 中所有文档"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="配置文件路径"),
):
    """手动触发消化"""
    cfg = _load_config(config)
    setup_logging(cfg.logging.level)

    typer.echo("消化引擎启动中...")
    typer.echo("注意：消化需要 LLM 支持，请确保 Ollama 已启动。")
    typer.echo("(完整消化管线需要异步运行环境)")


@app.command()
def ferment(
    depth: str = typer.Option("daily", "--depth", "-d", help="发酵深度: micro/daily/weekly/monthly"),
    doc_id: Optional[str] = typer.Option(None, "--doc-id", help="微发酵目标文档 ID"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="配置文件路径"),
):
    """手动触发发酵"""
    cfg = _load_config(config)
    setup_logging(cfg.logging.level)

    from pathlib import Path as P
    from oak.core.fermentation import FermentationEngine
    from oak.core.vault import VaultManager
    from oak.llm.prompts import PromptRegistry
    from oak.llm.router import LLMRouter
    from oak.vector.embedder import Embedder
    from oak.vector.chroma_store import ChromaStore
    from oak.graph.entity_graph import EntityGraph

    prompt_dir = P(__file__).parent / "prompts"
    prompt_registry = PromptRegistry(prompt_dir)
    llm_router = LLMRouter(cfg, prompt_registry)
    embedder = Embedder(model=cfg.digestion.embedding_model)
    chroma = ChromaStore(
        persist_dir=cfg.vault_path / ".oak" / "embeddings",
        collection_name="oak_documents",
    )
    graph = EntityGraph()
    vault = VaultManager(cfg)
    engine = FermentationEngine(
        config=cfg,
        llm_router=llm_router,
        embedder=embedder,
        chroma_store=chroma,
        entity_graph=graph,
    )

    async def _run():
        if depth == "micro" and doc_id:
            # 微发酵：对指定文档做即时关联检索
            from oak.models.document import Document
            doc_result = chroma.get_document(doc_id)
            if not doc_result:
                typer.echo(f"文档 {doc_id} 未找到。", err=True)
                raise typer.Exit(1)
            content, metadata = doc_result
            doc = Document(
                id=doc_id,
                title=metadata.get("title", "未知"),
                content=content,
            )
            suggestions = await engine.micro_ferment(doc)
            typer.echo(f"微发酵完成，发现 {len(suggestions)} 个关联建议：")
            for s in suggestions:
                typer.echo(f"  - {s.get('type')}: {s.get('doc_b')} (confidence={s.get('confidence', 0):.2f})")

        elif depth == "daily":
            # 日发酵：对所有近期文档
            typer.echo("日发酵启动中...")
            recent_docs = _load_recent_docs(chroma, vault)
            mocs = await engine.daily_ferment(recent_docs)
            typer.echo(f"日发酵完成，生成 {len(mocs)} 个 MOC：")
            for moc in mocs:
                vault.write_moc(moc)
                typer.echo(f"  - {moc.topic_name} ({len(moc.nodes)} 个节点)")

        elif depth == "weekly":
            # 周发酵
            typer.echo("周发酵启动中...")
            all_docs = _load_all_docs(chroma, vault)
            report = await engine.weekly_ferment(all_docs)
            report_path = vault.write_fermentation_report(report, "weekly")
            typer.echo(f"周发酵完成，报告已写入: {report_path}")

        elif depth == "monthly":
            # 月发酵
            typer.echo("月发酵启动中...")
            all_docs = _load_all_docs(chroma, vault)
            report = await engine.monthly_ferment(all_docs)
            report_path = vault.write_fermentation_report(report, "monthly")
            typer.echo(f"月发酵完成，报告已写入: {report_path}")

        else:
            typer.echo(f"未知发酵深度: {depth}", err=True)
            raise typer.Exit(1)

    asyncio.run(_run())


@app.command()
def status(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="配置文件路径"),
):
    """查看 OAK 状态"""
    cfg = _load_config(config)
    setup_logging(cfg.logging.level)

    from oak.core.vault import VaultManager
    vault = VaultManager(cfg)
    stats = vault.get_vault_stats()

    typer.echo("=== OAK Agent 状态 ===")
    typer.echo(f"Vault 路径: {cfg.vault_path}")
    typer.echo(f"Ollama: {cfg.ollama_host} ({cfg.ollama_model})")
    typer.echo(f"嵌入模型: {cfg.digestion.embedding_model}")
    typer.echo(f"发酵调度: 每日 {cfg.fermentation.daily_schedule}")
    typer.echo("")
    typer.echo("--- Vault 统计 ---")
    for key, value in stats.items():
        if key != "vault_path":
            typer.echo(f"  {key}: {value}")


@app.command()
def scan(
    paths: list[Path] = typer.Argument(..., help="要扫描的目录（可多个）"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="配置文件路径"),
    dry_run: bool = typer.Option(False, "--dry-run", help="仅扫描不处理"),
    no_recursive: bool = typer.Option(False, "--no-recursive", help="不递归扫描子目录"),
):
    """扫描目录，自动摄入→分析→写入 Obsidian→入知识库"""
    cfg = _load_config(config)
    setup_logging(cfg.logging.level)

    if dry_run:
        # 轻量级扫描：不初始化 LLM/向量库等重量级组件
        from oak.core.pipeline import AutoPipeline
        # 直接调用静态扫描方法，跳过 __init__
        discovered = AutoPipeline._scan_files(
            None,
            paths,
            {".md", ".pdf", ".docx", ".pptx"},
            {
                ".git", ".svn", ".hg", "__pycache__", ".venv", "venv",
                "node_modules", ".tox", ".mypy_cache", ".pytest_cache",
                "dist", "build", ".oak", ".obsidian",
            },
            not no_recursive,
        )
        typer.echo(f"[Dry Run] 扫描到 {len(discovered)} 个文件：")
        typer.echo("")
        for i, f in enumerate(discovered, 1):
            size = f.stat().st_size
            if size >= 1024 * 1024:
                size_str = f"{size / 1024 / 1024:.1f} MB"
            elif size >= 1024:
                size_str = f"{size / 1024:.1f} KB"
            else:
                size_str = f"{size} B"
            typer.echo(f"  {i:>4}. [{size_str:>10}]  {f}")
        if not discovered:
            typer.echo("  (未找到匹配的文件)")
        typer.echo("")
        typer.echo(f"共 {len(discovered)} 个文件")
        return

    from oak.core.pipeline import AutoPipeline

    pipeline = AutoPipeline(cfg)

    typer.echo(f"开始扫描 {len(paths)} 个目录...")
    stats = asyncio.run(pipeline.scan_and_process(
        scan_paths=paths,
        recursive=not no_recursive,
        dry_run=dry_run,
    ))

    typer.echo("")
    typer.echo("=== 处理完成 ===")
    typer.echo(f"  扫描文件: {stats['scanned']}")
    typer.echo(f"  已摄入:   {stats['ingested']}")
    typer.echo(f"  已消化:   {stats['digested']}")
    typer.echo(f"  写入 Vault: {stats['written_vault']}")
    typer.echo(f"  入知识库: {stats['stored_kb']}")
    typer.echo(f"  分类归档: {stats.get('organized', 0)}")
    typer.echo(f"  跳过(重复): {stats['skipped_dup']}")
    typer.echo(f"  跳过(错误): {stats['skipped_error']}")


@app.command()
def organize(
    paths: list[Path] = typer.Argument(..., help="要扫描分类的目录（可多个）"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="配置文件路径"),
    mode: str = typer.Option("copy", "--mode", "-m", help="模式: copy/move/write"),
    quick: bool = typer.Option(False, "--quick", help="快速模式（仅规则分类，不用 LLM）"),
    no_recursive: bool = typer.Option(False, "--no-recursive", help="不递归扫描子目录"),
):
    """扫描文件并自动分类归档到 D:\\AG_docs"""
    cfg = _load_config(config)
    setup_logging(cfg.logging.level)

    from oak.core.organizer import FileOrganizer

    organizer = FileOrganizer(cfg)

    if quick:
        # 快速模式：仅规则分类，不用 LLM
        typer.echo("快速分类模式（规则分类，不用 LLM）")
        stats = organizer.scan_and_organize(
            scan_paths=paths,
            mode=mode,
            recursive=not no_recursive,
        )
        typer.echo("")
        typer.echo("=== 分类完成 ===")
        typer.echo(f"  扫描: {stats['scanned']}")
        typer.echo(f"  已分类: {stats['classified']}")
        typer.echo(f"  错误: {stats['errors']}")
    else:
        # 完整模式：扫描 → 摄入 → LLM 消化 → 分类归档
        from oak.core.pipeline import AutoPipeline

        pipeline = AutoPipeline(cfg)
        typer.echo(f"开始扫描 {len(paths)} 个目录...")
        stats = asyncio.run(pipeline.scan_and_process(
            scan_paths=paths,
            recursive=not no_recursive,
        ))
        typer.echo("")
        typer.echo("=== 处理完成 ===")
        typer.echo(f"  扫描文件: {stats['scanned']}")
        typer.echo(f"  已消化:   {stats['digested']}")
        typer.echo(f"  分类归档: {stats.get('organized', 0)}")
        typer.echo(f"  跳过(错误): {stats['skipped_error']}")

    # 显示目录结构
    typer.echo("")
    typer.echo("=== D:\\AG_docs 目录结构 ===")
    structure = organizer.get_folder_structure()
    if structure:
        for name, count in structure.items():
            typer.echo(f"  {name}/ ({count} 个文件)")
    else:
        typer.echo("  (目录为空或不存在)")


@app.command()
def pipeline(
    paths: list[Path] = typer.Argument(..., help="要扫描的目录（可多个）"),
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="配置文件路径"),
    interval: int = typer.Option(3600, "--interval", "-i", help="循环间隔（秒）"),
    once: bool = typer.Option(False, "--once", help="仅执行一次"),
):
    """启动自动管线：定时扫描→分析→写入 Obsidian→入知识库"""
    cfg = _load_config(config)
    setup_logging(cfg.logging.level)

    from oak.core.pipeline import ScheduledPipeline

    scheduled = ScheduledPipeline(cfg, scan_paths=paths)

    if once:
        typer.echo("执行单次管线...")
        stats = asyncio.run(scheduled.run_once())
        typer.echo(f"完成: {stats}")
        return

    typer.echo(f"自动管线启动中... 间隔 {interval}s")
    typer.echo(f"监控目录: {[str(p) for p in paths]}")
    typer.echo("按 Ctrl+C 停止")

    try:
        asyncio.run(scheduled.run_loop(interval_seconds=interval))
    except KeyboardInterrupt:
        scheduled.stop()
        typer.echo("\n自动管线已停止。")


@app.command()
def daemon(
    config: Optional[Path] = typer.Option(None, "--config", "-c", help="配置文件路径"),
):
    """启动后台常驻服务"""
    cfg = _load_config(config)
    setup_logging(cfg.logging.level)

    import time
    from oak.core.ingestion import IngestionEngine
    from oak.core.vault import VaultManager

    typer.echo("OAK Daemon 启动中...")
    logger.info("daemon_starting")

    # 初始化 Vault
    vault = VaultManager(cfg)
    vault.initialize_vault()

    # 启动文件监控
    engine = IngestionEngine(cfg)
    observer = engine.create_file_watcher()
    observer.start()
    logger.info("daemon_file_watcher_started")

    # 启动配置热加载
    from oak.config import ConfigReloader
    config_path = Path(".oakrc.yaml")
    if config_path.exists():
        reloader = ConfigReloader(config_path, lambda: logger.info("config_hot_reloaded"))
        reloader.start_watching()

    # 启动 APScheduler 定时发酵任务
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from apscheduler.triggers.cron import CronTrigger
        scheduler = BackgroundScheduler()

        # 日发酵：每日 02:00
        from oak.core.fermentation import FermentationEngine
        from oak.llm.prompts import PromptRegistry
        from oak.llm.router import LLMRouter
        from oak.vector.embedder import Embedder
        from oak.vector.chroma_store import ChromaStore
        from oak.graph.entity_graph import EntityGraph
        from pathlib import Path as P

        prompt_dir = P(__file__).parent / "prompts"
        prompt_registry = PromptRegistry(prompt_dir)
        llm_router = LLMRouter(cfg, prompt_registry)
        embedder = Embedder(model=cfg.digestion.embedding_model)
        chroma = ChromaStore(
            persist_dir=cfg.vault_path / ".oak" / "embeddings",
            collection_name="oak_documents",
        )
        graph = EntityGraph()
        ferment_engine = FermentationEngine(
            config=cfg,
            llm_router=llm_router,
            embedder=embedder,
            chroma_store=chroma,
            entity_graph=graph,
        )

        def _run_daily_ferment():
            """日发酵任务"""
            import asyncio
            logger.info("scheduled_daily_ferment_triggered")
            loop = asyncio.new_event_loop()
            try:
                recent_docs = _load_recent_docs(chroma, vault)
                mocs = loop.run_until_complete(ferment_engine.daily_ferment(recent_docs))
                for moc in mocs:
                    vault.write_moc(moc)
                logger.info("scheduled_daily_ferment_complete", mocs=len(mocs))
            except Exception as e:
                logger.error("scheduled_daily_ferment_error", error=str(e))
            finally:
                loop.close()

        def _run_weekly_ferment():
            """周发酵任务"""
            import asyncio
            logger.info("scheduled_weekly_ferment_triggered")
            loop = asyncio.new_event_loop()
            try:
                all_docs = _load_all_docs(chroma, vault)
                report = loop.run_until_complete(ferment_engine.weekly_ferment(all_docs))
                vault.write_fermentation_report(report, "weekly")
                logger.info("scheduled_weekly_ferment_complete")
            except Exception as e:
                logger.error("scheduled_weekly_ferment_error", error=str(e))
            finally:
                loop.close()

        def _run_monthly_ferment():
            """月发酵任务"""
            import asyncio
            logger.info("scheduled_monthly_ferment_triggered")
            loop = asyncio.new_event_loop()
            try:
                all_docs = _load_all_docs(chroma, vault)
                report = loop.run_until_complete(ferment_engine.monthly_ferment(all_docs))
                vault.write_fermentation_report(report, "monthly")
                logger.info("scheduled_monthly_ferment_complete")
            except Exception as e:
                logger.error("scheduled_monthly_ferment_error", error=str(e))
            finally:
                loop.close()

        scheduler.add_job(
            _run_daily_ferment,
            trigger=CronTrigger.from_crontab(cfg.fermentation.daily_schedule),
            id="daily_ferment",
            name="日发酵",
        )
        scheduler.add_job(
            _run_weekly_ferment,
            trigger=CronTrigger.from_crontab(cfg.fermentation.weekly_schedule),
            id="weekly_ferment",
            name="周发酵",
        )
        scheduler.add_job(
            _run_monthly_ferment,
            trigger=CronTrigger.from_crontab("0 4 1 * *"),  # 每月 1 日 04:00
            id="monthly_ferment",
            name="月发酵",
        )
        scheduler.start()
        logger.info("daemon_scheduler_started",
                     daily=cfg.fermentation.daily_schedule,
                     weekly=cfg.fermentation.weekly_schedule)
        typer.echo(f"定时发酵已启动: 日({cfg.fermentation.daily_schedule}) 周({cfg.fermentation.weekly_schedule}) 月(0 4 1 * *)")
    except ImportError:
        logger.warning("apscheduler_not_installed, skipping scheduled fermentation")
        typer.echo("警告: APScheduler 未安装，定时发酵不可用。pip install apscheduler")
        scheduler = None
    except Exception as e:
        logger.error("daemon_scheduler_init_failed", error=str(e))
        scheduler = None

    typer.echo("OAK Daemon 运行中。按 Ctrl+C 停止。")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        if scheduler:
            scheduler.shutdown(wait=False)
        observer.stop()
        observer.join()
        typer.echo("\nOAK Daemon 已停止。")
        logger.info("daemon_stopped")


if __name__ == "__main__":
    app()
