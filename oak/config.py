"""OAK Agent 配置系统 — Pydantic BaseSettings + YAML + 热加载 + ako_config"""

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings

# ── 统一配置中心 ──────────────────────────────────────────────
sys.path.insert(0, "D:/AKO_Hub")
from core.ako_config import get_config

ako_cfg = get_config()

from oak.utils.logging import logger


class IngestionConfig(BaseSettings):
    """摄入配置"""
    monitor_paths: List[Path] = Field(default_factory=lambda: [Path.home() / "Downloads"])
    file_extensions: List[str] = Field(default=[".md", ".txt", ".pdf", ".docx", ".html"])
    inbox_ttl_days: int = Field(default=7, ge=1)


class FallbackLLMConfig(BaseSettings):
    """回退 LLM 配置"""
    provider: str = "minimax"
    model: str = "abab6.5s-chat"
    api_key: str = ""
    base_url: str = "https://api.minimax.chat/v1"


class DigestionConfig(BaseSettings):
    """消化配置"""
    embedding_model: str = "bge-m3"
    chunk_size: int = Field(default=512, ge=64, le=4096)
    chunk_overlap: int = Field(default=50, ge=0, le=512)
    llm_endpoint: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:7b"
    fallback_llm: FallbackLLMConfig = Field(default_factory=FallbackLLMConfig)


class FermentationConfig(BaseSettings):
    """发酵配置"""
    daily_schedule: str = "0 2 * * *"
    weekly_schedule: str = "0 4 * * 0"
    similarity_threshold: float = Field(default=0.72, ge=0.0, le=1.0)
    min_cluster_size: int = Field(default=3, ge=2)
    auto_link: bool = True


class OrganizerConfig(BaseSettings):
    """分类归档配置"""
    docs_path: Path = Field(default_factory=lambda: Path("D:/AG_docs"))
    mode: str = "copy"  # copy | move | write
    auto_classify: bool = True


class VaultConfig(BaseSettings):
    """仓库配置"""
    tag_taxonomy: List[str] = Field(default=["type", "domain", "status", "priority", "source"])
    template_engine: str = "jinja2"
    daily_note_format: str = "YYYY-MM-DD"


class HubConfig(BaseSettings):
    """Hub 双写配置 — 路径从 ako_cfg 派生"""
    enabled: bool = False
    chroma_root: str = Field(default_factory=lambda: ako_cfg.chroma_root)
    collection: str = Field(default_factory=lambda: ako_cfg.kb_collections.get("taoli_general_arch", "ako_taoli_general_arch"))


class LoggingConfig(BaseSettings):
    """日志配置"""
    level: str = "INFO"
    retention: str = "30 days"


class OAKConfig(BaseSettings):
    """OAK Agent 主配置

    支持环境变量（OAK_ 前缀）和 YAML 文件双重覆盖。
    """
    version: str = "0.1.0"
    vault_path: Path = Field(default_factory=lambda: Path("D:/AKOBUILD"))
    ollama_host: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:7b"

    ingestion: IngestionConfig = Field(default_factory=IngestionConfig)
    digestion: DigestionConfig = Field(default_factory=DigestionConfig)
    fermentation: FermentationConfig = Field(default_factory=FermentationConfig)
    vault: VaultConfig = Field(default_factory=VaultConfig)
    organizer: OrganizerConfig = Field(default_factory=OrganizerConfig)
    hub: HubConfig = Field(default_factory=HubConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)

    class Config:
        env_prefix = "OAK_"

    @classmethod
    def from_yaml(cls, yaml_path: Path) -> "OAKConfig":
        """从 YAML 文件加载配置"""
        if not yaml_path.exists():
            logger.warning("config_yaml_not_found", path=str(yaml_path))
            return cls()

        try:
            raw = yaml.safe_load(yaml_path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:
            logger.error("config_yaml_parse_error", path=str(yaml_path), error=str(e))
            return cls()

        # 展平嵌套配置
        flat: Dict[str, Any] = {}
        if "oak" in raw:
            flat.update(raw["oak"])
        for section in ["ingestion", "digestion", "fermentation", "vault", "hub", "logging"]:
            if section in raw:
                flat[section] = raw[section]

        return cls(**flat)


class ConfigReloader:
    """配置文件热加载器（基于 watchdog）"""

    def __init__(self, config_path: Path, callback) -> None:
        self.config_path = config_path
        self.callback = callback

    def on_modified(self, event) -> None:
        """watchdog 事件回调"""
        src = Path(event.src_path)
        if src == self.config_path or src.name == ".oakrc.yaml":
            logger.info("config_reloaded", path=str(self.config_path))
            self.callback()

    def start_watching(self):
        """启动文件监控"""
        from watchdog.observers import Observer
        from watchdog.events import FileSystemEventHandler

        class _Handler(FileSystemEventHandler):
            def __init__(self, reloader: ConfigReloader):
                self._reloader = reloader

            def on_modified(self_, event):
                self._reloader.on_modified(event)

        observer = Observer()
        watch_dir = self.config_path.parent if self.config_path.is_file() else self.config_path
        observer.schedule(_Handler(self), str(watch_dir), recursive=False)
        observer.daemon = True
        observer.start()
        logger.info("config_watcher_started", path=str(watch_dir))
        return observer
