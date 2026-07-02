"""聊天 turn 观测组件。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from app.core.logger import get_logger

LOGGER = get_logger(__name__)


@dataclass(slots=True, frozen=True)
class ChatTurnObservation:
    """统一描述一次聊天 turn 完成时的关键观测字段。"""

    request_id: str
    mode: Literal["non_stream", "stream"]
    session_id: str
    prepare_duration_ms: float
    graph_duration_ms: float
    commit_duration_ms: float
    checkpoint_duration_ms: float
    total_duration_ms: float
    finish_reason: str
    visited_nodes: tuple[str, ...] = field(default_factory=tuple)
    first_payload_duration_ms: float | None = None
    node_timing: dict[str, float] = field(default_factory=dict)
    error_category: str | None = None


class ChatTurnObserver:
    """统一记录聊天 turn 完成时的结构化日志字段。"""

    def log_completion(self, observation: ChatTurnObservation) -> None:
        """记录一次聊天 turn 完成日志。"""

        LOGGER.info(
            (
                "聊天请求完成：request_id=%s mode=%s session_id=%s "
                "prepare_ms=%.2f graph_ms=%.2f commit_ms=%.2f checkpoint_ms=%.2f "
                "total_ms=%.2f finish_reason=%s visited_nodes=%s first_payload_ms=%s "
                "error_category=%s node_timing=%s"
            ),
            observation.request_id,
            observation.mode,
            observation.session_id,
            observation.prepare_duration_ms,
            observation.graph_duration_ms,
            observation.commit_duration_ms,
            observation.checkpoint_duration_ms,
            observation.total_duration_ms,
            observation.finish_reason,
            "->".join(observation.visited_nodes) if observation.visited_nodes else "none",
            (
                f"{observation.first_payload_duration_ms:.2f}"
                if observation.first_payload_duration_ms is not None
                else "none"
            ),
            observation.error_category or "none",
            observation.node_timing or "none",
        )
