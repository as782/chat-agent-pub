"""施工计划意图识别与执行计划策略。"""

from __future__ import annotations

import re

from app.agent.state import ExecutionStep

_CONSTRUCTION_KEYWORDS = (
    "施工计划",
    "施工安排",
    "道路施工",
    "养护施工",
    "占道施工",
    "封道施工",
    "施工路段",
    "施工时间",
    "修路",
    "道路维修",
    "开工",
    "施工",
)
_POLICY_KEYWORDS = ("规定", "政策", "标准", "办理", "施工车辆", "施工单位")
_LIVE_TRAFFIC_KEYWORDS = ("路况", "堵", "拥堵", "缓行", "通行情况", "实时")
_ROAD_TOKEN_PATTERN = re.compile(
    r"(?:"
    r"[GS]\d{1,4}"
    r"|[\u4e00-\u9fff]{2,16}(?:高速公路|高速|绕城高速|绕城|环线高速|环线|快速路|国道|省道|大道|大桥|隧道|路段|连接线|联络线)"
    r")"
)


def has_explicit_construction_intent(message: str) -> bool:
    """判断当前问题是否明确要求查询道路施工计划。"""

    normalized_message = message.strip()
    if not any(keyword in normalized_message for keyword in _CONSTRUCTION_KEYWORDS):
        return False
    return not any(keyword in normalized_message for keyword in _POLICY_KEYWORDS)


def is_direct_road_construction_query(message: str) -> bool:
    """判断“明确道路对象 + 施工计划”查询，避免把道路方向误当 OD。

    这类问题的主对象已经是道路或高速编号，方向、时间、施工类型都只是施工计划筛选条件；
    不应再为了“往/到/去”等连接词触发起终点路线规划。
    """

    normalized_message = message.strip()
    if not has_explicit_construction_intent(normalized_message):
        return False
    return _ROAD_TOKEN_PATTERN.search(normalized_message) is not None


def is_road_direction_construction_query(message: str) -> bool:
    """兼容旧调用名，语义已扩展为直接道路施工计划查询。"""

    return is_direct_road_construction_query(message)


def build_construction_steps(message: str, *, has_od: bool) -> list[ExecutionStep] | None:
    """为明确施工问题生成稳定的最小执行步骤。"""

    if not has_explicit_construction_intent(message):
        return None

    steps: list[ExecutionStep] = []
    dependencies: list[str] = []
    if has_od and not is_direct_road_construction_query(message):
        steps.append(ExecutionStep("route_1", "route", "规划路线并提取沿途道路"))
        dependencies = ["route_1"]

    construction_step = ExecutionStep(
        "construction_1",
        "construction",
        "查询并筛选相关道路的施工计划",
        depends_on=dependencies,
    )
    steps.append(construction_step)

    answer_dependencies = ["construction_1"]
    if any(keyword in message for keyword in _LIVE_TRAFFIC_KEYWORDS):
        traffic_step = ExecutionStep(
            "traffic_1",
            "traffic",
            "查询相关道路的当前路况",
            depends_on=dependencies,
        )
        steps.append(traffic_step)
        answer_dependencies.append("traffic_1")

    steps.append(
        ExecutionStep(
            "answer_1",
            "answer",
            "根据施工计划和相关查询结果回答用户",
            depends_on=answer_dependencies,
        )
    )
    return steps
