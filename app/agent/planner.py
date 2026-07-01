"""Agent 规划器模块。
负责根据用户问题给出业务分类和最小执行计划。
当前同时支持规则式规划和可选的 LLM planner，并统一输出 ExecutionPlan。
"""

from __future__ import annotations

from functools import lru_cache
from re import compile as re_compile

from app.agent.knowledge_support_catalog import (
    KnowledgeSupportMatch,
    load_default_knowledge_support_catalog,
)
from app.agent.planning.execution_plan_finalization_policy import (
    ExecutionPlanFinalizationCallbacks,
)
from app.agent.planning.execution_plan_logging_policy import (
    format_execution_plan_log,
)
from app.agent.planning.execution_policy import resolve_execution_mode
from app.agent.planning.metadata_hint_policy import (
    deduplicate_strings,
    infer_report_compare_mode,
    infer_report_scope,
    infer_service_facility_type,
    infer_service_keyword,
    infer_time_range,
    infer_travel_mode,
    strip_query_prefix,
)
from app.agent.planning.planner_callback_factory import (
    build_planner_execution_plan_finalization_callbacks,
)
from app.agent.planning.planner_message_policy import build_planner_messages
from app.agent.planning.planner_policy_bundle import (
    PlannerStaticPolicyBundle,
    PlannerStaticPolicyKeywordConfig,
    build_planner_service_static_policy_bundle,
)
from app.agent.planning.policy_query_policy import (
    build_policy_subject_keywords,
    infer_od_policy_subject,
    infer_policy_focus,
    infer_policy_keywords,
    infer_policy_query_type,
    infer_policy_subject,
    looks_like_green_channel_free_query,
    normalize_od_policy_subject,
    normalize_policy_subject,
)
from app.agent.planning.primary_category_policy import (
    infer_primary_category,
    looks_like_generic_highway_report_query,
    normalize_primary_category,
    should_force_network_report,
)
from app.agent.planning.query_intent_policy import (
    has_direct_traffic_target,
    infer_answer_focus,
    infer_traffic_focus,
    looks_like_calculation_query,
    looks_like_od_fee_or_free_query,
    looks_like_od_policy_query,
    looks_like_od_toll_query,
    looks_like_time_query,
    looks_like_traffic_status_query,
    normalize_expression_text,
    resolve_general_tool_name,
)
from app.agent.planning.route_helper_policy import (
    extract_od_pair,
    looks_like_toll_station_attribution_query,
)
from app.agent.planning.route_policy import (
    derive_recommended_route,
)
from app.agent.planning.runtime_facade import build_planner_runtime_facade
from app.agent.planning.step_metadata_facade import (
    build_planner_service_step_metadata_facade,
)
from app.agent.planning.traffic_metadata_policy import (
    looks_like_road_code,
    normalize_traffic_metadata,
)
from app.agent.planning.traffic_query_policy import (
    extract_explicit_road_targets,
    has_explicit_report_intent,
    normalize_traffic_road_candidate,
    normalize_traffic_target,
    should_force_multi_road_traffic,
)
from app.agent.prompts import PLANNER_JSON_OUTPUT_PROMPT, PLANNER_PROMPT
from app.agent.road_inference import infer_traffic_context
from app.agent.state import (
    AgentState,
    ExecutionPlan,
    ProblemCategory,
)
from app.agent.tool_traffic_intent import looks_like_traffic_query_v1
from app.clients.llm_client import LlmClient, LlmInputMessage
from app.core.config import Settings, get_settings
from app.core.logger import get_logger

LOGGER = get_logger(__name__)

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


class PlannerService:
    """规划器服务。
    使用LLM 对问题进行分类和规划。
    """

    def __init__(
        self,
        *,
        llm_client: LlmClient | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._llm_client = llm_client
        self._settings = settings or get_settings()
        self._step_metadata_facade = build_planner_service_step_metadata_facade(
            service_cls=PlannerService,
            normalize_traffic_metadata=lambda **kwargs: normalize_traffic_metadata(
                metadata=kwargs["metadata"],
                latest_user_message=kwargs["latest_user_message"],
                normalize_traffic_target=normalize_traffic_target,
            ),
        )
        self._runtime_facade = build_planner_runtime_facade(
            service=self,
            llm_client=self._llm_client,
            settings=self._settings,
            clarification_policy_scope_keywords=_PLANNER_CLARIFICATION_POLICY_SCOPE_KEYWORDS,
        )

    @staticmethod
    @lru_cache(maxsize=1)
    def _build_static_policy_bundle() -> PlannerStaticPolicyBundle:
        return build_planner_service_static_policy_bundle(
            service_cls=PlannerService,
            infer_traffic_context=infer_traffic_context,
            looks_like_traffic_query_v1=looks_like_traffic_query_v1,
            keyword_config=_PLANNER_STATIC_POLICY_KEYWORD_CONFIG,
        )

    def _build_execution_plan_finalization_callbacks(self) -> ExecutionPlanFinalizationCallbacks:
        return build_planner_execution_plan_finalization_callbacks(
            resolve_execution_mode=resolve_execution_mode,
            derive_recommended_route=derive_recommended_route,
        )

    async def build_plan_async(self, state: AgentState) -> ExecutionPlan:
        """根据当前状态生成分类与执行计划。"""
        try:
            plan = await self._runtime_facade.build_plan_with_llm(state)
        except Exception as exception:  # noqa: BLE001
            LOGGER.warning(
                "LLM planner 规划失败, error=%s",
                str(exception)
            )
            plan = self._runtime_facade.build_fallback_plan(state)

        LOGGER.info(format_execution_plan_log(plan))
        return plan

    def _build_planner_messages(self, state: AgentState) -> list[LlmInputMessage]:
        """构造 planner LLM 的输入消息。"""

        latest_user_message = str(state.get("latest_user_message", ""))
        return build_planner_messages(
            latest_user_message=latest_user_message,
            planner_prompt=PLANNER_PROMPT,
            planner_json_output_prompt=PLANNER_JSON_OUTPUT_PROMPT,
        )

    @staticmethod
    def _strip_query_prefix(message: str) -> str:
        """移除常见知识库/前缀标记，保留纯查询文本。"""

        return strip_query_prefix(message)

    @staticmethod
    def _infer_travel_mode(message: str) -> str | None:
        """根据问题文本推断出行方式。"""

        return infer_travel_mode(message)

    @staticmethod
    def _infer_time_range(message: str) -> str | None:
        """推断路况查询的时间范围。"""

        return infer_time_range(message)

    @staticmethod
    def _normalize_traffic_target(message: str) -> str:
        """清理路况查询目标，保留更接近道路/路线的文本。"""

        return normalize_traffic_target(message)

    @staticmethod
    def _extract_explicit_road_targets(message: str) -> list[str]:
        """提取用户显式提到的多个道路/高速名称。"""

        return extract_explicit_road_targets(
            message,
            looks_like_road_code=looks_like_road_code,
        )

    @staticmethod
    def _normalize_traffic_road_candidate(value: str) -> str | None:
        """Strip request phrases and reject generic highway placeholders."""

        return normalize_traffic_road_candidate(
            value,
            looks_like_road_code=looks_like_road_code,
        )

    @staticmethod
    def _has_explicit_report_intent(message: str) -> bool:
        """识别用户是否明确要求路网/报表类输出。"""

        return has_explicit_report_intent(
            message,
            report_intent_keywords=_REPORT_INTENT_KEYWORDS,
        )

    @staticmethod
    def _should_force_multi_road_traffic(latest_user_message: str) -> bool:
        """多个指定道路的路况/车流比较优先走 traffic，而不是路网报表。"""

        return should_force_multi_road_traffic(
            latest_user_message,
            extract_explicit_road_targets=PlannerService._extract_explicit_road_targets,
            has_explicit_report_intent=PlannerService._has_explicit_report_intent,
            network_traffic_keywords=_NETWORK_TRAFFIC_KEYWORDS,
            multi_road_compare_keywords=_MULTI_ROAD_COMPARE_KEYWORDS,
        )

    @staticmethod
    def _deduplicate_strings(values: list[str]) -> list[str]:
        return deduplicate_strings(values)

    @staticmethod
    def _infer_service_keyword(message: str) -> str | None:
        """推断服务区查询的核心关键词。"""

        return infer_service_keyword(message)

    @staticmethod
    def _infer_service_facility_type(message: str) -> str | None:
        """推断服务区问题关注的设施类型。"""

        return infer_service_facility_type(message)

    @staticmethod
    def _infer_policy_query_type(message: str) -> str:
        """推断知识库检索类型。"""

        return infer_policy_query_type(
            message,
            callbacks=PlannerService._build_static_policy_bundle().policy_query_callbacks,
        )

    @staticmethod
    def _infer_policy_keywords(message: str) -> list[str]:
        """从问题里提取政策检索关键词。"""

        return infer_policy_keywords(
            message,
            callbacks=PlannerService._build_static_policy_bundle().policy_query_callbacks,
            config=PlannerService._build_static_policy_bundle().policy_query_config,
        )

    @staticmethod
    def _infer_policy_focus(message: str) -> str | None:
        """推断政策问题的回答焦点。"""

        return infer_policy_focus(
            message,
            callbacks=PlannerService._build_static_policy_bundle().policy_query_callbacks,
            config=PlannerService._build_static_policy_bundle().policy_query_config,
        )

    @staticmethod
    def _infer_policy_subject(message: str) -> str | None:
        """提取政策范围或资格判断题中的主体对象。"""

        return infer_policy_subject(message)

    @staticmethod
    def _normalize_policy_subject(value: str) -> str | None:
        return normalize_policy_subject(value)

    @staticmethod
    def _infer_od_policy_subject(message: str) -> str | None:
        """提取 OD 政策收费问题中的车辆/货物主体。"""

        return infer_od_policy_subject(
            message,
            config=PlannerService._build_static_policy_bundle().policy_query_config,
            callbacks=PlannerService._build_static_policy_bundle().policy_query_callbacks,
        )

    @staticmethod
    def _normalize_od_policy_subject(value: str) -> str | None:
        return normalize_od_policy_subject(
            value,
            config=PlannerService._build_static_policy_bundle().policy_query_config,
        )

    @staticmethod
    def _build_policy_subject_keywords(*, subject: str, message: str) -> list[str]:
        return build_policy_subject_keywords(
            subject=subject,
            message=message,
            callbacks=PlannerService._build_static_policy_bundle().policy_query_callbacks,
        )

    @staticmethod
    def _looks_like_green_channel_free_query(message: str, *, subject: str) -> bool:
        return looks_like_green_channel_free_query(message, subject=subject)

    @staticmethod
    def _infer_report_scope(message: str) -> str | None:
        """推断报表查询范围。"""

        return infer_report_scope(message)

    @staticmethod
    def _infer_report_compare_mode(message: str) -> str | None:
        """推断报表是否需要对比模式。"""

        return infer_report_compare_mode(message)

    @staticmethod
    def _normalize_primary_category(
        *,
        latest_user_message: str,
        primary_category: ProblemCategory,
    ) -> ProblemCategory:
        """对全省/整体类路况问题做兜底纠偏。"""

        return normalize_primary_category(
            latest_user_message=latest_user_message,
            primary_category=primary_category,
            callbacks=PlannerService._build_static_policy_bundle().primary_category_callbacks,
            config=PlannerService._build_static_policy_bundle().primary_category_config,
        )

    @staticmethod
    def _should_force_network_report(latest_user_message: str) -> bool:
        """识别更适合走全路网报表分支的问题。"""

        return should_force_network_report(
            latest_user_message=latest_user_message,
            callbacks=PlannerService._build_static_policy_bundle().primary_category_callbacks,
            config=PlannerService._build_static_policy_bundle().primary_category_config,
        )

    @staticmethod
    def _looks_like_generic_highway_report_query(latest_user_message: str) -> bool:
        """识别没有具体道路对象的高速整体路况问法。"""

        return looks_like_generic_highway_report_query(
            latest_user_message=latest_user_message,
            callbacks=PlannerService._build_static_policy_bundle().primary_category_callbacks,
            config=PlannerService._build_static_policy_bundle().primary_category_config,
        )

    @staticmethod
    def _resolve_general_tool_name(latest_user_message: str) -> str | None:
        return resolve_general_tool_name(
            latest_user_message,
            config=PlannerService._build_static_policy_bundle().query_intent_config,
        )

    @staticmethod
    def _looks_like_time_query(latest_user_message: str, normalized_message: str) -> bool:
        return looks_like_time_query(
            latest_user_message,
            normalized_message,
            config=PlannerService._build_static_policy_bundle().query_intent_config,
        )

    @staticmethod
    def _looks_like_calculation_query(latest_user_message: str, normalized_message: str) -> bool:
        return looks_like_calculation_query(
            latest_user_message,
            normalized_message,
            config=PlannerService._build_static_policy_bundle().query_intent_config,
        )

    @staticmethod
    def _normalize_expression_text(message: str) -> str:
        """将常见中文算式符号规整成便于识别的表达式文本。"""

        return normalize_expression_text(message)

    @staticmethod
    def _looks_like_od_query(latest_user_message: str) -> bool:
        """Detect origin-destination style queries that need route context."""

        return PlannerService._extract_od_pair(latest_user_message) is not None

    @staticmethod
    def _looks_like_soft_traffic_status_query(latest_user_message: str) -> bool:
        return any(keyword in latest_user_message for keyword in _TRAFFIC_STATUS_SOFT_KEYWORDS)

    @staticmethod
    def _has_direct_traffic_target(latest_user_message: str) -> bool:
        return has_direct_traffic_target(
            latest_user_message,
            callbacks=PlannerService._build_static_policy_bundle().query_intent_callbacks,
            config=PlannerService._build_static_policy_bundle().query_intent_config,
        )

    @staticmethod
    def _looks_like_traffic_status_query(latest_user_message: str) -> bool:
        return looks_like_traffic_status_query(
            latest_user_message,
            callbacks=PlannerService._build_static_policy_bundle().query_intent_callbacks,
            config=PlannerService._build_static_policy_bundle().query_intent_config,
        )

    @staticmethod
    def _looks_like_od_toll_query(latest_user_message: str) -> bool:
        return looks_like_od_toll_query(
            latest_user_message,
            looks_like_od_query=PlannerService._looks_like_od_query,
            config=PlannerService._build_static_policy_bundle().query_intent_config,
        )

    @staticmethod
    def _looks_like_od_fee_or_free_query(latest_user_message: str) -> bool:
        return looks_like_od_fee_or_free_query(
            latest_user_message,
            looks_like_od_query=PlannerService._looks_like_od_query,
        )

    @staticmethod
    def _looks_like_od_policy_query(latest_user_message: str) -> bool:
        return looks_like_od_policy_query(
            latest_user_message,
            looks_like_od_query=PlannerService._looks_like_od_query,
            config=PlannerService._build_static_policy_bundle().query_intent_config,
        )

    @staticmethod
    def _looks_like_knowledge_support_query(latest_user_message: str) -> bool:
        return PlannerService._match_knowledge_support_query(latest_user_message) is not None

    @staticmethod
    def _match_knowledge_support_query(
        latest_user_message: str,
    ) -> KnowledgeSupportMatch | None:
        return load_default_knowledge_support_catalog().match(latest_user_message)

    @staticmethod
    def _infer_primary_category(
        *,
        latest_user_message: str,
        has_requested_tools: bool,
    ) -> ProblemCategory:
        """Rule-based primary category optimized for OD routing and OD traffic queries."""

        return infer_primary_category(
            latest_user_message=latest_user_message,
            has_requested_tools=has_requested_tools,
            callbacks=PlannerService._build_static_policy_bundle().primary_category_callbacks,
            config=PlannerService._build_static_policy_bundle().primary_category_config,
        )

    @staticmethod
    def _infer_traffic_focus(message: str) -> str | None:
        """Infer whether the user mainly cares about congestion, incidents or controls."""

        return infer_traffic_focus(
            message,
            looks_like_toll_station_attribution_query=looks_like_toll_station_attribution_query,
        )

    @staticmethod
    def _infer_answer_focus(message: str, primary_category: ProblemCategory) -> str | None:
        return infer_answer_focus(
            message,
            primary_category,
            callbacks=PlannerService._build_static_policy_bundle().query_intent_callbacks,
            config=PlannerService._build_static_policy_bundle().query_intent_config,
        )

    @staticmethod
    def _extract_od_pair(message: str) -> dict[str, str] | None:
        """Extract origin/destination with a fallback regex for colloquial OD questions."""

        return extract_od_pair(
            message,
            callbacks=PlannerService._build_static_policy_bundle().route_helper_callbacks,
            config=PlannerService._build_static_policy_bundle().route_helper_config,
        )
