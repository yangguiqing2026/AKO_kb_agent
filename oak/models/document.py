"""文档模型 — Document / Chunk / Entity"""

import hashlib
import secrets
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from oak.models.tag import Tag


def _generate_doc_id() -> str:
    """生成 doc-xxxxxxxxxxxx 格式 ID"""
    return f"doc-{secrets.token_hex(6)}"


class Entity(BaseModel):
    """从文档中提取的实体"""
    name: str = Field(..., min_length=1)
    entity_type: str = Field(default="concept")  # person, org, tech, project, concept
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    occurrences: int = Field(default=1, ge=1)


class Chunk(BaseModel):
    """文档分块"""
    chunk_id: str = Field(default_factory=lambda: f"chk-{secrets.token_hex(4)}")
    content: str
    start_char: int = Field(default=0, ge=0)
    end_char: int = Field(default=0, ge=0)
    embedding: Optional[List[float]] = None


class Document(BaseModel):
    """核心文档模型"""
    id: str = Field(default_factory=_generate_doc_id, pattern=r"^doc-[a-z0-9]{12}$")
    title: str
    content: str
    source_path: Optional[str] = None
    source_type: str = Field(default="local", pattern=r"^(web|local|email|clip|manual)$")
    ingestion_time: datetime = Field(default_factory=datetime.utcnow)
    modified_time: datetime = Field(default_factory=datetime.utcnow)
    tags: List[Tag] = Field(default_factory=list)
    entities: List[Entity] = Field(default_factory=list)
    chunks: List[Chunk] = Field(default_factory=list)
    embeddings: Optional[List[float]] = None
    outgoing_links: List[str] = Field(default_factory=list)
    incoming_links: List[str] = Field(default_factory=list)
    fermentation_score: float = Field(default=0.0, ge=0.0)
    content_hash: str = Field(default="")
    access_count: int = Field(default=0, ge=0)
    summary: str = Field(default="")
    key_decisions: List[str] = Field(default_factory=list)

    @field_validator('id')
    @classmethod
    def validate_id(cls, v: str) -> str:
        if not v.startswith('doc-'):
            raise ValueError('ID must start with doc-')
        return v

    def compute_hash(self) -> str:
        """计算内容哈希用于去重"""
        return hashlib.sha256(self.content.encode("utf-8")).hexdigest()[:16]

    def model_post_init(self, __context) -> None:
        if not self.content_hash:
            self.content_hash = self.compute_hash()
