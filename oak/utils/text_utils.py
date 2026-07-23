"""文本处理工具 — 清洗、分块（Chunking）"""

import re
from typing import List

from oak.models.document import Chunk


def clean_text(text: str) -> str:
    """基础文本清洗"""
    # 统一换行符
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # 去除连续多个空行（保留最多 2 个）
    text = re.sub(r"\n{3,}", "\n\n", text)
    # 去除行尾空白
    lines = [line.rstrip() for line in text.split("\n")]
    return "\n".join(lines).strip()


def extract_title_from_markdown(content: str) -> str:
    """从 Markdown 内容中提取标题（第一个 # 标题）"""
    match = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    if match:
        return match.group(1).strip()
    # 回退：取第一行非空文本
    for line in content.split("\n"):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped[:100]
    return "Untitled"


def chunk_text(
    text: str,
    chunk_size: int = 512,
    chunk_overlap: int = 50,
) -> List[Chunk]:
    """将文本分块

    Args:
        text: 待分块文本
        chunk_size: 每块最大字符数
        chunk_overlap: 块间重叠字符数

    Returns:
        Chunk 列表
    """
    if not text:
        return []

    chunks: List[Chunk] = []
    start = 0
    text_len = len(text)

    while start < text_len:
        end = min(start + chunk_size, text_len)

        # 尝试在自然断点处截断（段落 > 句子 > 词）
        if end < text_len:
            chunk_text_slice = text[start:end]
            # 优先在段落断点切分
            last_para = chunk_text_slice.rfind("\n\n")
            if last_para > chunk_size // 2:
                end = start + last_para + 2
            else:
                # 其次在句子断点
                for sep in ["。", ".", "\n", " "]:
                    last_sep = chunk_text_slice.rfind(sep)
                    if last_sep > chunk_size // 2:
                        end = start + last_sep + len(sep)
                        break

        chunk_content = text[start:end].strip()
        if chunk_content:
            chunks.append(Chunk(
                content=chunk_content,
                start_char=start,
                end_char=end,
            ))

        # 滑动窗口
        start = end - chunk_overlap
        if start >= text_len:
            break

    return chunks


def extract_wiki_links(text: str) -> List[str]:
    """提取 Obsidian 双向链接 [[...]]"""
    return re.findall(r"\[\[([^\]]+)\]\]", text)


def extract_tags_from_text(text: str) -> List[str]:
    """提取文本中的 #标签"""
    return re.findall(r"#([\w/\-]+)", text)
