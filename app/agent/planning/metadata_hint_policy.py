"""Planner metadata hint 纯规则。"""

from __future__ import annotations


def strip_query_prefix(message: str) -> str:
    """移除常见知识库/前缀标记，保留纯查询文本。"""

    stripped_message = message.strip()
    lowered_message = stripped_message.lower()
    for prefix in ("知识库:", "knowledge:", "konwledge:"):
        if lowered_message.startswith(prefix):
            return stripped_message[len(prefix) :].strip()
    return stripped_message


def infer_travel_mode(message: str) -> str:
    """根据问题文本推断出行方式。"""

    if any(keyword in message for keyword in ("公交", "地铁", "轻轨")):
        return "public_transit"
    if any(keyword in message for keyword in ("步行",)):
        return "walking"
    if any(keyword in message for keyword in ("骑行", "骑车", "自行车")):
        return "cycling"
    if any(keyword in message for keyword in ("开车", "驾车", "自驾", "汽车", "高速")):
        return "driving"
    return "auto"


def infer_time_range(message: str) -> str | None:
    """推断路况查询的时间范围。"""

    if any(keyword in message for keyword in ("当前", "现在", "实时", "此刻")):
        return "current"
    if "今天" in message:
        return "today"
    if "明天" in message:
        return "tomorrow"
    if "昨天" in message:
        return "yesterday"
    return None


def deduplicate_strings(values: list[str]) -> list[str]:
    """保持顺序去重。"""

    seen: set[str] = set()
    ordered_values: list[str] = []
    for value in values:
        normalized_value = value.strip()
        if not normalized_value or normalized_value in seen:
            continue
        seen.add(normalized_value)
        ordered_values.append(normalized_value)
    return ordered_values


def infer_service_keyword(message: str) -> str | None:
    """推断服务区查询的核心关键词。"""

    keyword = message.strip()
    for suffix in (
        "服务区",
        "充电桩",
        "充电站",
        "充电",
        "加油站",
        "餐厅",
        "商店",
        "便利店",
        "有什么",
        "有哪些",
        "怎么样",
        "情况",
        "信息",
    ):
        keyword = keyword.replace(suffix, " ")
    keyword = " ".join(keyword.split()).strip()
    return keyword or None


def infer_service_facility_type(message: str) -> str | None:
    """推断服务区问题关注的设施类型。"""

    if any(keyword in message for keyword in ("充电桩", "充电站", "充电")):
        return "charging"
    if any(keyword in message for keyword in ("加油站",)):
        return "fuel"
    if any(keyword in message for keyword in ("餐厅", "商店", "便利店", "超市")):
        return "commercial"
    return None


def infer_report_scope(message: str) -> str | None:
    """推断报表查询范围。"""

    if any(keyword in message for keyword in ("全路网", "路网", "全省", "全网", "整体", "汇总")):
        return "network"
    return None


def infer_report_compare_mode(message: str) -> str | None:
    """推断报表是否需要对比模式。"""

    if any(keyword in message for keyword in ("对比", "比较", "变化", "同比", "环比")):
        return "compare"
    return None
