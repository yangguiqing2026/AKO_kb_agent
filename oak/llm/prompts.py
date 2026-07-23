"""提示词管理 — PromptName / PromptTemplate / PromptRegistry"""

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

import yaml

from oak.utils.logging import logger


class PromptName(str, Enum):
    """提示词名称枚举"""
    SUMMARIZE = "summarize_document"
    INFER_TAGS = "infer_tags"
    DISCOVER_LINKS = "discover_links"
    GENERATE_MOC = "generate_moc"
    DISTILL = "distill_knowledge"


@dataclass
class PromptTemplate:
    """提示词模板"""
    name: PromptName
    system: str
    user: str
    temperature: float = 0.3
    max_tokens: int = 512

    def format(self, **kwargs) -> dict:
        """格式化提示词，返回 system + user + 参数"""
        return {
            "system": self.system,
            "user": self.user.format(**kwargs),
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }


class PromptRegistry:
    """提示词注册表，支持从 YAML 文件热加载"""

    def __init__(self, prompt_dir: Optional[Path] = None):
        self._prompts: dict[PromptName, PromptTemplate] = {}
        self._prompt_dir = prompt_dir
        if prompt_dir and prompt_dir.exists():
            self._load_all()

    def _load_all(self) -> None:
        """加载目录下所有 YAML 提示词文件"""
        assert self._prompt_dir is not None
        for yaml_file in self._prompt_dir.glob("*.yaml"):
            try:
                data = yaml.safe_load(yaml_file.read_text(encoding="utf-8"))
                if not data or "name" not in data:
                    continue
                prompt = PromptTemplate(
                    name=PromptName(data["name"]),
                    system=data.get("system", ""),
                    user=data.get("user", ""),
                    temperature=data.get("temperature", 0.3),
                    max_tokens=data.get("max_tokens", 512),
                )
                self._prompts[prompt.name] = prompt
            except Exception as e:
                logger.warning("prompt_load_failed", file=str(yaml_file), error=str(e))

    def get(self, name: PromptName) -> PromptTemplate:
        """获取提示词模板"""
        if name not in self._prompts:
            raise KeyError(f"Prompt '{name}' not found. Available: {list(self._prompts.keys())}")
        return self._prompts[name]

    def reload(self) -> None:
        """热重载提示词"""
        self._prompts.clear()
        self._load_all()
        logger.info("prompts_reloaded", count=len(self._prompts))

    def register(self, template: PromptTemplate) -> None:
        """手动注册提示词"""
        self._prompts[template.name] = template

    @property
    def available(self) -> list[str]:
        """可用提示词列表"""
        return [p.value for p in self._prompts.keys()]
