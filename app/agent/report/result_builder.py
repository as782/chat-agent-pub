"""路况报告结果构建器 —— 规范化 API 响应、装配 prompt 上下文。"""

from __future__ import annotations

from collections.abc import Callable

from app.agent.catalog.event import resolve_event_type_name, resolve_sub_event_type
from app.agent.catalog.event_filter import should_filter_report_event
from app.agent.prompts.common import REPORT_CONTEXT_PROMPT_PREFIX


def build_report_normalized_result(
    response_payload: dict[str, object] | list[dict[str, object]],
) -> dict[str, object]:
    """从 API 响应构建紧凑的执行器结果。"""

    if isinstance(response_payload, list):
        return {
            "record_count": len(response_payload),
            "query_time": None,
            "congestion_total_mile": None,
            "congestion_top_count": 0,
            "major_top_count": 0,
            "accident_top_count": 0,
            "control_top_count": 0,
            "exit_top_count": 0,
            "congestion_top_items": [],
            "major_top_items": [],
            "accident_top_items": [],
            "control_top_items": [],
            "exit_top_items": [],
        }

    query_time = _string_or_placeholder(response_payload.get("queryTime"))
    congestion_total_mile = _extract_congestion_total_mile(response_payload)
    congestion_top_items = _extract_payload_items(response_payload, "congestionTopN")
    major_top_items = _extract_payload_items(response_payload, "majorTopN")
    accident_top_items = _extract_payload_items(response_payload, "accidentTopN")
    control_top_items = _extract_payload_items(response_payload, "controlTopN")
    exit_top_items = _extract_payload_items(response_payload, "exitTopN")

    filtered_congestion_items = _filter_report_items(
        congestion_top_items,
        should_filter_report_event,
    )
    filtered_major_items = _filter_report_items(
        major_top_items,
        _should_filter_major_event,
    )
    filtered_control_items = _filter_report_items(
        control_top_items,
        should_filter_report_event,
    )
    filtered_accident_items = _filter_report_items(
        accident_top_items,
        should_filter_report_event,
    )

    return {
        "record_count": 1,
        "query_time": query_time,
        "congestion_total_mile": congestion_total_mile,
        "congestion_top_count": len(filtered_congestion_items),
        "major_top_count": len(filtered_major_items),
        "accident_top_count": len(filtered_accident_items),
        "control_top_count": len(filtered_control_items),
        "exit_top_count": len(exit_top_items),
        "congestion_top_items": filtered_congestion_items,
        "major_top_items": filtered_major_items,
        "accident_top_items": filtered_accident_items,
        "control_top_items": filtered_control_items,
        "exit_top_items": exit_top_items,
    }


def build_report_context(
    response_payload: dict[str, object] | list[dict[str, object]],
) -> str:
    """构建供 answer 生成使用的 prompt 片段。"""

    from app.agent.report.context_assembler import build_compact_report_context  # 延迟导入避免循环

    return "\n".join(
        [
            REPORT_CONTEXT_PROMPT_PREFIX,
            build_compact_report_context(response_payload),
        ]
    )


# ---------------------------------------------------------------------------
# 共享格式化助手 —— 供 result_builder 与 context_assembler 共同使用
# ---------------------------------------------------------------------------


def _string_or_placeholder(value: object | None) -> str:
    if value is None:
        return "未知"
    text = str(value).strip()
    return text if text else "未知"


def _format_number(value: object | None) -> str:
    if value is None:
        return "未知"
    if isinstance(value, str):
        text = value.strip()
        return text if text else "未知"
    return str(value)


def _format_direction(*candidates: object | None) -> str:
    mapping = {
        "0": "双向",
        "00": "双向",
        "双向": "双向",
        "1": "上行",
        "01": "上行",
        "100700": "上行",
        "上行": "上行",
        "2": "下行",
        "02": "下行",
        "100701": "下行",
        "下行": "下行",
    }
    for candidate in candidates:
        if candidate is None:
            continue
        text = str(candidate).strip()
        if not text:
            continue
        if text in mapping:
            return mapping[text]
        if any("\u4e00" <= char <= "\u9fff" for char in text):
            return text
    for candidate in candidates:
        if candidate is None:
            continue
        text = str(candidate).strip()
        if text:
            return text
    return "未知"


def _format_milestone(value: object | None) -> str:
    if value is None:
        return "未知"
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("K"):
            text = text[1:]
        return text if text else "未知"
    return str(value)


def _format_entrance_label(value: object | None) -> str:
    mapping = {
        "0": "出口",
        "1": "入口",
        "出口": "出口",
        "入口": "入口",
    }
    if value is None:
        return "未知"
    text = str(value).strip()
    if not text:
        return "未知"
    return mapping.get(text, text)


def _format_event_category(
    event_class: object | None,
    event_type: object | None,
    sub_event_type_id: object | None = None,
) -> str:
    class_label = _string_or_placeholder(event_class)
    type_label = _string_or_placeholder(event_type)

    resolved_class_label = resolve_event_type_name(class_label) or class_label
    resolved_type_label = resolve_event_type_name(type_label) or type_label
    if resolved_type_label == "未知" or resolved_type_label == resolved_class_label:
        category = resolved_class_label
    else:
        category = f"{resolved_class_label}（{resolved_type_label}）"

    sub_event = resolve_sub_event_type(sub_event_type_id)
    if sub_event is None or sub_event["name"] == "无":
        return category
    return f"{category} / 小类 {sub_event['name']}"


def _extract_payload_items(
    response_payload: dict[str, object] | list[dict[str, object]],
    key: str,
) -> list[dict[str, object]]:
    if not isinstance(response_payload, dict):
        return []
    items = response_payload.get(key, [])
    if not isinstance(items, list):
        return []
    return [item for item in items if isinstance(item, dict)]


def _extract_congestion_total_mile(response_payload: dict[str, object]) -> object | None:
    congestion_payload = response_payload.get("congestion")
    if isinstance(congestion_payload, dict):
        total_mile = congestion_payload.get("totalMile")
        if total_mile is not None:
            return total_mile
    if "congestionTotalMile" in response_payload:
        return response_payload.get("congestionTotalMile")
    return None


def _should_filter_major_event(item: dict[str, object]) -> bool:
    event_type = _string_or_placeholder(item.get("eventType"))
    control_type = _string_or_placeholder(item.get("controlType"))
    return event_type in {"01", "97"} or control_type == "10110"


def _filter_report_items(
    items: list[dict[str, object]],
    predicate: Callable[[dict[str, object]], bool],
) -> list[dict[str, object]]:
    return [item for item in items if not predicate(item)]
