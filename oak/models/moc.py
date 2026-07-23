"""MOC（Map of Content）模型"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class MOCNode(BaseModel):
    """MOC 中的节点"""
    doc_id: str
    title: str
    description: str = ""
    is_core: bool = False  # 核心节点 vs 关联节点


class MOCRelation(BaseModel):
    """MOC 中发现的关联"""
    doc_a_id: str
    doc_b_id: str
    link_type: str = Field(..., pattern=r"^(direct|method|bridge|complementary)$")
    confidence: float = Field(..., ge=0.0, le=1.0)
    reason: str = ""


class MOC(BaseModel):
    """Map of Content — 发酵的结晶物"""
    fermentation_id: str = Field(..., description="发酵批次 ID，如 fc-20260620-001")
    topic_name: str
    topic_definition: str = ""
    nodes: List[MOCNode] = Field(default_factory=list)
    relations: List[MOCRelation] = Field(default_factory=list)
    orphan_doc_ids: List[str] = Field(default_factory=list)  # 待发酵孤立节点
    action_items: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    source_doc_ids: List[str] = Field(default_factory=list)
    output_path: Optional[str] = None  # 写入 Vault 后的路径
