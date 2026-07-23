"""OAK Agent 自动处理管线 — 独立运行脚本

用法:
    python scripts/auto_pipeline.py                          # 扫描默认目录
    python scripts/auto_pipeline.py --scan D:/Documents      # 扫描指定目录
    python scripts/auto_pipeline.py --scan D:/Documents D:/Downloads  # 多目录
    python scripts/auto_pipeline.py --dry-run                # 仅扫描不处理
    python scripts/auto_pipeline.py --loop --interval 3600   # 每小时循环
"""

import argparse
import asyncio
import sys
from pathlib import Path

# 确保项目根目录在 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from oak.config import OAKConfig
from oak.core.pipeline import AutoPipeline, ScheduledPipeline
from oak.utils.logging import setup_logging


def main():
    parser = argparse.ArgumentParser(description="OAK Agent 自动处理管线")
    parser.add_argument(
        "--scan", nargs="+", type=Path,
        help="要扫描的目录（可多个）",
    )
    parser.add_argument(
        "--config", type=Path, default=None,
        help="配置文件路径",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="仅扫描，不处理",
    )
    parser.add_argument(
        "--no-recursive", action="store_true",
        help="不递归扫描子目录",
    )
    parser.add_argument(
        "--loop", action="store_true",
        help="循环扫描模式",
    )
    parser.add_argument(
        "--interval", type=int, default=3600,
        help="循环间隔秒数（默认 3600 = 1小时）",
    )
    args = parser.parse_args()

    # 加载配置
    config_path = args.config
    if not config_path:
        for default in [Path(".oakrc.yaml"), Path.home() / ".oakrc.yaml"]:
            if default.exists():
                config_path = default
                break

    cfg = OAKConfig.from_yaml(config_path) if config_path else OAKConfig()
    setup_logging(cfg.logging.level)

    # 确定扫描路径
    scan_paths = args.scan or list(cfg.ingestion.monitor_paths)
    if not scan_paths:
        print("错误: 未指定扫描目录，请使用 --scan 或在 .oakrc.yaml 中配置 monitor_paths")
        sys.exit(1)

    print("=" * 60)
    print("  OAK Agent — 自动处理管线")
    print("=" * 60)
    print(f"  Vault 路径:    {cfg.vault_path}")
    print(f"  嵌入模型:      {cfg.digestion.embedding_model}")
    print(f"  LLM 模型:      {cfg.ollama_model}")
    print(f"  回退 LLM:      {cfg.digestion.fallback_llm.provider} ({cfg.digestion.fallback_llm.model})")
    print(f"  扫描目录:      {[str(p) for p in scan_paths]}")
    print(f"  递归扫描:      {not args.no_recursive}")
    print(f"  Dry Run:       {args.dry_run}")
    print(f"  循环模式:      {args.loop}")
    if args.loop:
        print(f"  循环间隔:      {args.interval}s")
    print("=" * 60)
    print()

    if args.loop:
        # 循环模式
        scheduled = ScheduledPipeline(cfg, scan_paths=scan_paths)
        try:
            asyncio.run(scheduled.run_loop(interval_seconds=args.interval))
        except KeyboardInterrupt:
            scheduled.stop()
            print("\n管线已停止。")
    else:
        # 单次模式
        pipeline = AutoPipeline(cfg)
        stats = asyncio.run(pipeline.scan_and_process(
            scan_paths=scan_paths,
            recursive=not args.no_recursive,
            dry_run=args.dry_run,
        ))

        print()
        print("=" * 60)
        print("  处理结果")
        print("=" * 60)
        print(f"  扫描文件:     {stats['scanned']}")
        print(f"  已摄入:       {stats['ingested']}")
        print(f"  已消化:       {stats['digested']}")
        print(f"  写入 Vault:   {stats['written_vault']}")
        print(f"  入知识库:     {stats['stored_kb']}")
        print(f"  跳过(重复):   {stats['skipped_dup']}")
        print(f"  跳过(错误):   {stats['skipped_error']}")
        print("=" * 60)


if __name__ == "__main__":
    main()
