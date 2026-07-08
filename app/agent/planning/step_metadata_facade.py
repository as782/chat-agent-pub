"""Planner step metadata facade。"""

from __future__ import annotations

from collections.abc import Callable

from app.agent.core.state import ExecutorType, ProblemCategory
from app.agent.planning.planner_callback_factory import (
    build_planner_step_metadata_inference_callbacks,
)
from app.agent.planning.step_metadata_inference_policy import infer_step_metadata


class PlannerStepMetadataFacade:
    """封装 Planner step metadata 的推导、合并与规范化。"""

    def __init__(
        self,
        *,
        infer_step_metadata: Callable[..., dict[str, object]],
        normalize_traffic_metadata: Callable[..., dict[str, object]],
    ) -> None:
        self._infer_step_metadata = infer_step_metadata
        self._normalize_traffic_metadata = normalize_traffic_metadata

    def infer_step_metadata(
        self,
        *,
        executor: ExecutorType,
        latest_user_message: str,
        primary_category: ProblemCategory,
    ) -> dict[str, object]:
        """根据 executor 和当前问题推导可执行的 metadata。"""

        return self._infer_step_metadata(
            executor=executor,
            latest_user_message=latest_user_message,
            primary_category=primary_category,
        )

    def enrich_step_metadata(
        self,
        *,
        executor: ExecutorType,
        metadata: dict[str, object],
        latest_user_message: str,
        primary_category: ProblemCategory,
    ) -> dict[str, object]:
        """为步骤补齐该 executor 需要的稳定参数。"""

        merged_metadata = dict(metadata)
        inferred_metadata = self.infer_step_metadata(
            executor=executor,
            latest_user_message=latest_user_message,
            primary_category=primary_category,
        )
        for key, value in inferred_metadata.items():
            if key not in merged_metadata or self.is_empty_metadata_value(merged_metadata[key]):
                merged_metadata[key] = value
        if executor == "rag" and inferred_metadata.get("query_type") == "policy_scope_check":
            merged_metadata["query_type"] = "policy_scope_check"
            if not self.is_empty_metadata_value(inferred_metadata.get("keywords")):
                merged_metadata["keywords"] = inferred_metadata["keywords"]
            if not self.is_empty_metadata_value(inferred_metadata.get("subject")):
                merged_metadata["subject"] = inferred_metadata["subject"]
            if self.is_empty_metadata_value(
                merged_metadata.get("focus")
            ) and not self.is_empty_metadata_value(inferred_metadata.get("focus")):
                merged_metadata["focus"] = inferred_metadata["focus"]
        if executor == "traffic":
            merged_metadata = self._normalize_traffic_metadata(
                metadata=merged_metadata,
                latest_user_message=latest_user_message,
            )
        return merged_metadata

    @staticmethod
    def is_empty_metadata_value(value: object) -> bool:
        """判断 metadata 值是否为空。"""

        return value is None or value == "" or value == [] or value == {}


def build_planner_step_metadata_facade(
    *,
    infer_step_metadata,
    normalize_traffic_metadata,
) -> PlannerStepMetadataFacade:
    """基于 PlannerService 风格 façade 方法构建 step metadata facade。"""

    return PlannerStepMetadataFacade(
        infer_step_metadata=infer_step_metadata,
        normalize_traffic_metadata=normalize_traffic_metadata,
    )


def build_planner_service_step_metadata_facade(
    *,
    service_cls,
    normalize_traffic_metadata,
) -> PlannerStepMetadataFacade:
    """基于 PlannerService 类方法装配 step metadata facade。"""

    return PlannerStepMetadataFacade(
        infer_step_metadata=lambda **kwargs: infer_step_metadata(
            executor=kwargs["executor"],
            latest_user_message=kwargs["latest_user_message"],
            primary_category=kwargs["primary_category"],
            callbacks=build_planner_step_metadata_inference_callbacks(service_cls=service_cls),
        ),
        normalize_traffic_metadata=normalize_traffic_metadata,
    )
