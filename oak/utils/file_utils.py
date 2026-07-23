"""文件操作工具 — 哈希、原子写入、文件名规范化"""

import hashlib
import re
from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from oak.utils.logging import logger


def compute_file_hash(filepath: Path, algorithm: str = "sha256") -> str:
    """计算文件内容哈希"""
    h = hashlib.new(algorithm)
    h.update(filepath.read_bytes())
    return h.hexdigest()[:16]


def compute_text_hash(text: str, algorithm: str = "sha256") -> str:
    """计算文本内容哈希"""
    h = hashlib.new(algorithm)
    h.update(text.encode("utf-8"))
    return h.hexdigest()[:16]


@contextmanager
def atomic_write(filepath: Path) -> Generator[Path, None, None]:
    """原子写入：先写临时文件，再 rename"""
    tmp = filepath.with_suffix(filepath.suffix + ".tmp")
    try:
        yield tmp
        tmp.rename(filepath)
        logger.debug("atomic_write_success", path=str(filepath))
    except Exception:
        if tmp.exists():
            tmp.unlink()
        logger.error("atomic_write_failed", path=str(filepath))
        raise


def sanitize_filename(name: str) -> str:
    """规范化文件名，替换 Obsidian 不允许的特殊字符"""
    # 替换 Windows/Obsidian 不允许的字符
    sanitized = re.sub(r'[\\/:*?"<>|]', '-', name)
    # 去除首尾空白
    sanitized = sanitized.strip()
    # 限制长度
    if len(sanitized) > 200:
        sanitized = sanitized[:200]
    return sanitized or "untitled"


def ensure_directory(path: Path) -> Path:
    """确保目录存在"""
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_markdown(filepath: Path) -> tuple[dict, str]:
    """读取 Markdown 文件，分离 Frontmatter 和正文

    Returns:
        (frontmatter_dict, body_text)
    """
    import yaml

    content = filepath.read_text(encoding="utf-8")

    # 解析 Frontmatter
    frontmatter: dict = {}
    body = content
    if content.startswith("---"):
        parts = content.split("---", 2)
        if len(parts) >= 3:
            try:
                frontmatter = yaml.safe_load(parts[1]) or {}
            except yaml.YAMLError:
                frontmatter = {}
            body = parts[2].strip()

    return frontmatter, body


def write_markdown(filepath: Path, frontmatter: dict, body: str) -> None:
    """写入 Markdown 文件（含 Frontmatter）"""
    import yaml

    lines = ["---\n"]
    lines.append(yaml.dump(frontmatter, allow_unicode=True, default_flow_style=False))
    lines.append("---\n\n")
    lines.append(body)

    with atomic_write(filepath) as tmp:
        tmp.write_text("".join(lines), encoding="utf-8")
