"""标签模型 — Tag / TagType / Taxonomy / TagFeedback / TagAccuracyTracker"""

from collections import defaultdict
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class TagType(str, Enum):
    """四层标签体系"""
    TYPE = "type"
    DOMAIN = "domain"
    STATUS = "status"
    PRIORITY = "priority"
    SOURCE = "source"


class Tag(BaseModel):
    """不可变标签，利于哈希"""
    name: str = Field(..., min_length=1, max_length=50)
    category: TagType
    confidence: float = Field(..., ge=0.0, le=1.0)
    source: str = Field(default="rule", pattern=r"^(rule|embedding|llm|manual)$")
    usage_count: int = Field(default=0, ge=0)  # P2: 使用次数
    last_used: Optional[datetime] = Field(default=None)  # P2: 最后使用时间

    class Config:
        frozen = True

    @property
    def full_name(self) -> str:
        """返回完整标签名，如 type/article"""
        return f"{self.category.value}/{self.name}"


class TagFeedback(BaseModel):
    """P2: 用户对标签的反馈"""
    doc_id: str
    tag_full_name: str  # type/article 格式
    action: str = Field(..., pattern=r"^(accept|reject|modify)$")
    suggested_tag: Optional[str] = None  # modify 时的建议标签
    feedback_time: datetime = Field(default_factory=datetime.utcnow)
    source: str = Field(default="manual")

    @property
    def tag_category(self) -> Optional[TagType]:
        """从 full_name 提取类别"""
        try:
            parts = self.tag_full_name.split("/", 1)
            if len(parts) == 2:
                return TagType(parts[0])
        except (ValueError, IndexError):
            pass
        return None

    @property
    def tag_name(self) -> Optional[str]:
        """从 full_name 提取名称"""
        parts = self.tag_full_name.split("/", 1)
        if len(parts) == 2:
            return parts[1]
        return None


class TagAccuracyTracker(BaseModel):
    """P2: 标签准确率追踪器

    追踪每个标签类别(source)的准确率，用于反馈学习。
    """
    # {source: {total: int, accepted: int, rejected: int}}
    _stats: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    _category_stats: Dict[str, Dict[str, int]] = Field(default_factory=dict)
    _feedback_history: List[TagFeedback] = Field(default_factory=list)

    def record_feedback(self, feedback: TagFeedback) -> None:
        """记录用户反馈"""
        self._feedback_history.append(feedback)

        source = feedback.source
        if source not in self._stats:
            self._stats[source] = {"total": 0, "accepted": 0, "rejected": 0}

        self._stats[source]["total"] += 1
        if feedback.action == "accept":
            self._stats[source]["accepted"] += 1
        elif feedback.action == "reject":
            self._stats[source]["rejected"] += 1

        # 按类别追踪
        category = feedback.tag_category
        if category:
            cat_key = category.value
            if cat_key not in self._category_stats:
                self._category_stats[cat_key] = {"total": 0, "accepted": 0, "rejected": 0}
            self._category_stats[cat_key]["total"] += 1
            if feedback.action == "accept":
                self._category_stats[cat_key]["accepted"] += 1
            elif feedback.action == "reject":
                self._category_stats[cat_key]["rejected"] += 1

    def get_accuracy(self, source: Optional[str] = None) -> float:
        """获取标签准确率

        Args:
            source: 标签来源 (rule/embedding/llm/manual)，None 表示全局

        Returns:
            准确率 0.0~1.0
        """
        if source and source in self._stats:
            s = self._stats[source]
            return s["accepted"] / max(s["total"], 1)
        if not source:
            total = sum(s["total"] for s in self._stats.values())
            accepted = sum(s["accepted"] for s in self._stats.values())
            return accepted / max(total, 1)
        return 0.0

    def get_category_accuracy(self, category: TagType) -> float:
        """获取某类别的标签准确率"""
        cat_key = category.value
        if cat_key in self._category_stats:
            s = self._category_stats[cat_key]
            return s["accepted"] / max(s["total"], 1)
        return 0.0

    def get_low_accuracy_sources(self, threshold: float = 0.5) -> List[str]:
        """获取低于阈值的标签来源"""
        return [
            source for source, s in self._stats.items()
            if s["total"] >= 5 and s["accepted"] / max(s["total"], 1) < threshold
        ]

    def get_report(self) -> Dict:
        """生成准确率报告"""
        report = {
            "overall_accuracy": self.get_accuracy(),
            "total_feedbacks": len(self._feedback_history),
            "by_source": {},
            "by_category": {},
            "low_accuracy_alerts": self.get_low_accuracy_sources(),
            "generated_at": datetime.utcnow().isoformat(),
        }
        for source in self._stats:
            report["by_source"][source] = {
                "total": self._stats[source]["total"],
                "accuracy": self.get_accuracy(source),
            }
        for cat_key in self._category_stats:
            report["by_category"][cat_key] = {
                "total": self._category_stats[cat_key]["total"],
                "accuracy": self.get_accuracy(TagType(cat_key)),
            }
        return report


class Taxonomy(BaseModel):
    """标签分类体系定义"""
    type_tags: List[str] = Field(default_factory=lambda: [
        "article", "paper", "note", "meeting", "idea", "reference"
    ])
    domain_tags: List[str] = Field(default_factory=lambda: [
        "tech", "biz", "design", "research", "personal", "project"
    ])
    status_tags: List[str] = Field(default_factory=lambda: [
        "raw", "digested", "fermented", "distilled", "archived"
    ])
    priority_tags: List[str] = Field(default_factory=lambda: [
        "P0", "P1", "P2", "P3"
    ])
    source_tags: List[str] = Field(default_factory=lambda: [
        "web", "local", "email", "clip", "manual"
    ])

    def all_valid_tags(self) -> dict[TagType, List[str]]:
        return {
            TagType.TYPE: self.type_tags,
            TagType.DOMAIN: self.domain_tags,
            TagType.STATUS: self.status_tags,
            TagType.PRIORITY: self.priority_tags,
            TagType.SOURCE: self.source_tags,
        }
