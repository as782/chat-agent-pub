"""Planner clarification 纠偏规则。"""

from __future__ import annotations

from collections.abc import Callable

from app.agent.core.state import ProblemCategory


def should_ignore_llm_clarification(
    *,
    latest_user_message: str,
    primary_category: ProblemCategory,
    looks_like_od_policy_query: Callable[[str], bool],
    infer_policy_subject: Callable[[str], str | None],
    looks_like_green_channel_free_query: Callable[[str, str], bool],
    looks_like_od_query: Callable[[str], bool],
    policy_scope_keywords: tuple[str, ...],
) -> bool:
    """Ignore route-vs-traffic clarifications for identifiable OD / policy scope queries."""

    if primary_category == "policy":
        if looks_like_od_policy_query(latest_user_message):
            return True
        inferred_policy_subject = infer_policy_subject(latest_user_message)
        if inferred_policy_subject is not None and (
            looks_like_green_channel_free_query(
                latest_user_message,
                inferred_policy_subject,
            )
            or any(keyword in latest_user_message for keyword in policy_scope_keywords)
        ):
            return True
    if primary_category not in {"route_planning", "traffic_status"}:
        return False
    return looks_like_od_query(latest_user_message)
