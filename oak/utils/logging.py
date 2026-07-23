"""loguru 结构化日志配置"""

import sys

from loguru import logger


def setup_logging(level: str = "INFO", log_dir: str = "logs") -> None:
    """配置全局日志"""
    logger.remove()  # 移除默认 handler

    # 控制台输出
    logger.add(
        sys.stdout,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        ),
        level=level,
    )

    # 文件日志（按天轮转）
    logger.add(
        f"{log_dir}/oak_{{time:YYYY-MM-DD}}.log",
        rotation="00:00",
        retention="30 days",
        format=(
            "{time:YYYY-MM-DD HH:mm:ss} | "
            "{level: <8} | "
            "{name}:{function}:{line} | "
            "{message}"
        ),
        level="DEBUG",
    )


__all__ = ["logger", "setup_logging"]
