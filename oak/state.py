"""LangGraph 风格状态机 — FermentationState + 状态转换"""

from enum import Enum
from typing import List, TypedDict

from oak.models.document import Document, Entity
from oak.models.moc import MOC
from oak.utils.logging import logger


class StatePhase(str, Enum):
    """状态机阶段"""
    IDLE = "idle"
    INGESTION = "ingestion"
    DIGESTION = "digestion"
    FERMENTATION = "fermentation"
    COMPLETED = "completed"
    ERROR = "error"


class LogEntry(TypedDict):
    """执行日志条目"""
    phase: str
    message: str
    doc_id: str
    timestamp: str


class LinkSuggestion(TypedDict):
    """连接建议"""
    doc_a_id: str
    doc_b_id: str
    reason: str
    confidence: float


class FermentationState(TypedDict):
    """发酵状态机状态

    State Transitions:
        IDLE → INGESTION → DIGESTION → FERMENTATION → COMPLETED → IDLE
        任意阶段 → ERROR → IDLE（可恢复）
    """
    phase: StatePhase
    documents: List[Document]        # 待处理 / 处理中的文档
    processed_docs: List[Document]   # 已处理的文档
    entities: List[Entity]           # 提取的实体
    suggestions: List[LinkSuggestion]  # 连接建议
    mocs: List[MOC]                  # 生成的 MOC
    log: List[LogEntry]              # 执行日志
    error: str                       # 错误信息


def create_initial_state() -> FermentationState:
    """创建初始状态"""
    return FermentationState(
        phase=StatePhase.IDLE,
        documents=[],
        processed_docs=[],
        entities=[],
        suggestions=[],
        mocs=[],
        log=[],
        error="",
    )


# 合法状态转换表
VALID_TRANSITIONS = {
    StatePhase.IDLE: {StatePhase.INGESTION},
    StatePhase.INGESTION: {StatePhase.DIGESTION, StatePhase.ERROR},
    StatePhase.DIGESTION: {StatePhase.FERMENTATION, StatePhase.ERROR},
    StatePhase.FERMENTATION: {StatePhase.COMPLETED, StatePhase.ERROR},
    StatePhase.COMPLETED: {StatePhase.IDLE},
    StatePhase.ERROR: {StatePhase.IDLE},
}


def transition_state(state: FermentationState, new_phase: StatePhase) -> FermentationState:
    """执行状态转换

    Args:
        state: 当前状态
        new_phase: 目标阶段

    Returns:
        更新后的状态

    Raises:
        ValueError: 非法状态转换
    """
    current = state["phase"]
    if new_phase not in VALID_TRANSITIONS.get(current, set()):
        raise ValueError(f"Invalid transition: {current} → {new_phase}")

    logger.info("state_transition", from_phase=current.value, to_phase=new_phase.value)
    state["phase"] = new_phase
    return state


# ── 状态机节点函数（必须以 _node 结尾） ──────────────────────────

def ingestion_node(state: FermentationState) -> FermentationState:
    """摄入节点：将状态从 IDLE 推进到 INGESTION"""
    return transition_state(state, StatePhase.INGESTION)


def digestion_node(state: FermentationState) -> FermentationState:
    """消化节点：将状态从 INGESTION 推进到 DIGESTION"""
    return transition_state(state, StatePhase.DIGESTION)


def fermentation_node(state: FermentationState) -> FermentationState:
    """发酵节点：将状态从 DIGESTION 推进到 FERMENTATION"""
    return transition_state(state, StatePhase.FERMENTATION)


def completion_node(state: FermentationState) -> FermentationState:
    """完成节点：将状态从 FERMENTATION 推进到 COMPLETED"""
    return transition_state(state, StatePhase.COMPLETED)


def reset_node(state: FermentationState) -> FermentationState:
    """重置节点：将状态从 COMPLETED/ERROR 回到 IDLE"""
    return transition_state(state, StatePhase.IDLE)
