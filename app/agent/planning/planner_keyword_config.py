"""Planner 静态关键词配置。

从 `app/agent/core/planner.py` 提取的模块级关键词常量和静态策略配置。
用于主分类、意图识别、OD 匹配、报表判断等规则式路由。
"""

from __future__ import annotations

from re import compile as re_compile

from app.agent.planning.planner_policy_bundle import (
    PlannerStaticPolicyKeywordConfig,
)

_NETWORK_SCOPE_KEYWORDS: tuple[str, ...] = (
    "全路网",
    "路网",
    "全省",
    "省内",
    "整体",
    "总体",
    "总体情况",
    "全省内",
    "全部线路",
    "所有线路",
    "全域",
    "全网",
    "概况",
    "汇总",
    "汇总情况",
)
_NETWORK_TRAFFIC_KEYWORDS: tuple[str, ...] = (
    "路况",
    "高速",
    "通行",
    "拥堵",
    "事故",
    "施工",
    "封闭",
    "缓行",
    "实时",
)
_TIME_QUERY_KEYWORDS: tuple[str, ...] = (
    "当前时间",
    "现在时间",
    "现在几点",
    "几点了",
    "多少点",
    "现在多少点",
    "日期",
    "今天几号",
    "今天日期",
    "现在日期",
    "当前日期",
    "时间",
)
_CALCULATION_KEYWORDS: tuple[str, ...] = (
    "计算",
    "算一下",
    "帮我算",
)
_OD_ROUTE_PATTERNS = (
    re_compile(
        r"(?:[\u4e00-\u9fffA-Za-z0-9·\-\s]{0,20})从"
        r"(?P<origin>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20})"
        r"(?P<connector>到|至|前往|去往|往|去|回)"
        r"(?P<destination>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20})"
    ),
    re_compile(
        r"(?:从)?(?P<origin>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20})"
        r"(?P<connector>到|至|前往|去往|往|去|回)"
        r"(?P<destination>[\u4e00-\u9fffA-Za-z0-9·\-]{2,20})"
    ),
)
_ROUTE_INTENT_KEYWORDS: tuple[str, ...] = (
    "怎么走",
    "怎么去",
    "如何走",
    "如何去",
    "路线",
    "导航",
    "通行",
    "堵不堵",
    "堵吗",
    "拥堵吗",
    "堵",
)
_EXPLICIT_ROUTE_QUERY_KEYWORDS: tuple[str, ...] = (
    "怎么走",
    "如何走",
    "怎么去",
    "如何去",
    "走哪条路",
    "走哪条",
    "哪条路最快",
    "哪条高速",
    "最快",
    "推荐路线",
    "推荐一下路线",
    "推荐一下",
    "推荐",
    "路线",
    "导航",
    "怎么开",
    "如何开",
)
_TRAFFIC_STATUS_SOFT_KEYWORDS: tuple[str, ...] = (
    "怎么样",
    "咋样",
    "能看一下",
    "看一下",
    "正常吗",
    "正常通行吗",
    "是正常的吗",
    "可以上吗",
    "能走吗",
    "好走吗",
)
_TRAFFIC_STATUS_HARD_KEYWORDS: tuple[str, ...] = (
    "路况",
    "堵车",
    "堵不堵",
    "堵吗",
    "堵",
    "拥堵",
    "缓行",
    "通行情况",
    "通行",
    "畅通",
    "管制",
    "封闭",
    "封道",
    "封路",
    "施工",
    "事故",
    "关闭",
)
_DIRECT_TRAFFIC_TARGET_KEYWORDS: tuple[str, ...] = (
    "收费站",
    "收费口",
    "进口",
    "出口",
    "枢纽",
    "互通",
    "服务区",
    "隧道",
    "路段",
)
_DIRECT_TRAFFIC_ALIAS_PATTERN = re_compile(r"[\u4e00-\u9fffA-Za-z0-9]{2,8}高(?:速)?")
_SIDE_LOCATION_PATTERN = re_compile(r"[\u4e00-\u9fffA-Za-z0-9]{2,12}[东西南北]")
_OD_TOLL_QUERY_KEYWORDS: tuple[str, ...] = (
    "收费多少",
    "收费吗",
    "收费不收费",
    "过路费",
    "通行费",
    "费用多少",
    "多少费用",
    "多少钱",
    "花费多少",
    "收费标准",
)
_OD_POLICY_INTENT_KEYWORDS: tuple[str, ...] = (
    "政策",
    "规定",
    "要求",
    "标准",
    "免费",
    "费用",
    "收费",
    "交费",
    "要交",
    "交多少",
    "多少钱",
    "过路费",
    "通行费",
    "收费标准",
    "免不免费",
    "能不能免费",
    "是否免费",
    "绿通",
    "绿色通道",
    "免费通行",
    "整车合法装载",
    "核定载质量",
    "载质量",
    "载重",
    "拉多少货",
    "装多少",
    "能拉多少",
    "能装多少",
    "最多一趟",
    "有什么要求",
    "装载要求",
    "通行要求",
)
_OD_POLICY_SUBJECT_KEYWORDS: tuple[str, ...] = (
    "货车",
    "车辆",
    "农机",
    "机械",
    "收割机",
    "联合收割机",
    "货",
    "货物",
    "农产品",
    "鲜活农产品",
    "蔬菜",
    "水果",
    "水产",
    "畜禽",
    "鲜",
    "新鲜",
)
_OD_POLICY_SUBJECT_PREFIXES: tuple[str, ...] = (
    "请问",
    "咨询",
    "想问",
    "问下",
    "帮我查",
    "帮我查下",
    "帮我查一下",
    "帮我看",
    "帮我看看",
    "帮我确认",
    "我想问",
    "我想咨询",
    "我想知道",
    "我想了解",
    "我用",
    "用",
    "我开",
    "开",
    "我驾驶",
    "驾驶",
    "自驾",
)
_OD_POLICY_GENERIC_SUBJECTS: tuple[str, ...] = (
    "我",
    "我车",
    "我的车",
    "开车",
    "自驾",
    "车辆",
    "车",
    "高速",
    "高速上",
    "走高速",
    "路线",
    "路上",
)
_NON_ROUTE_CONTEXT_KEYWORDS: tuple[str, ...] = (
    "怎么",
    "如何",
    "哪",
    "哪里",
    "去哪里",
    "从哪",
    "从哪里",
    "今天",
    "明天",
    "昨天",
    "昨日",
    "现在",
    "当前",
    "目前",
    "早上",
    "上午",
    "中午",
    "下午",
    "晚上",
    "凌晨",
    "节假日",
    "收费",
    "过路费",
    "通行费",
    "免费",
)
_REPORT_INTENT_KEYWORDS: tuple[str, ...] = (
    "全路网",
    "路网",
    "全省",
    "全网",
    "日报",
    "周报",
    "月报",
    "报表",
    "表格",
)
_MULTI_ROAD_COMPARE_KEYWORDS: tuple[str, ...] = (
    "对比",
    "比较",
    "哪条",
    "哪个",
    "更堵",
    "更挤",
    "更大",
    "更严重",
    "车流量",
    "流量",
)
_PLANNER_STATIC_POLICY_KEYWORD_CONFIG = PlannerStaticPolicyKeywordConfig(
    network_scope_keywords=_NETWORK_SCOPE_KEYWORDS,
    network_traffic_keywords=_NETWORK_TRAFFIC_KEYWORDS,
    direct_traffic_target_keywords=_DIRECT_TRAFFIC_TARGET_KEYWORDS,
    od_route_patterns=_OD_ROUTE_PATTERNS,
    od_policy_subject_prefixes=_OD_POLICY_SUBJECT_PREFIXES,
    od_policy_generic_subjects=_OD_POLICY_GENERIC_SUBJECTS,
    explicit_route_query_keywords=_EXPLICIT_ROUTE_QUERY_KEYWORDS,
    direct_traffic_alias_pattern=_DIRECT_TRAFFIC_ALIAS_PATTERN,
    time_query_keywords=_TIME_QUERY_KEYWORDS,
    calculation_keywords=_CALCULATION_KEYWORDS,
    traffic_status_hard_keywords=_TRAFFIC_STATUS_HARD_KEYWORDS,
    od_toll_query_keywords=_OD_TOLL_QUERY_KEYWORDS,
    od_policy_intent_keywords=_OD_POLICY_INTENT_KEYWORDS,
    od_policy_subject_keywords=_OD_POLICY_SUBJECT_KEYWORDS,
    side_location_pattern=_SIDE_LOCATION_PATTERN,
)

_PLANNER_CLARIFICATION_POLICY_SCOPE_KEYWORDS = (
    "绿通",
    "绿色通道",
    "鲜活农产品",
    "目录",
    "范围",
    "属于",
    "算不算",
)
