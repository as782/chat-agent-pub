"""Planner 政策 query 识别与主体推导策略。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from re import Pattern, search
from re import sub as re_sub

from app.agent.knowledge_support_catalog import KnowledgeSupportMatch


@dataclass(frozen=True, slots=True)
class PolicyQueryPolicyConfig:
    """政策 query 推导所需的静态配置。"""

    od_route_patterns: tuple[Pattern[str], ...]
    od_policy_subject_prefixes: tuple[str, ...]
    od_policy_generic_subjects: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PolicyQueryPolicyCallbacks:
    """政策 query 推导依赖的外部判断。"""

    match_knowledge_support_query: Callable[[str], KnowledgeSupportMatch | None]
    looks_like_od_policy_query: Callable[[str], bool]
    looks_like_od_fee_or_free_query: Callable[[str], bool]
    deduplicate_strings: Callable[[list[str]], list[str]]


def infer_policy_query_type(
    message: str,
    *,
    callbacks: PolicyQueryPolicyCallbacks,
) -> str:
    """推断知识库检索类型。"""

    knowledge_support_match = callbacks.match_knowledge_support_query(message)
    if knowledge_support_match is not None:
        return knowledge_support_match.query_type
    if infer_policy_subject(message) is not None and any(
        keyword in message
        for keyword in (
            "绿通",
            "绿色通道",
            "鲜活农产品",
            "目录",
            "范围",
            "属于",
            "算不算",
            "能不能",
            "可不可以",
            "适不适用",
        )
    ):
        return "policy_scope_check"
    inferred_policy_subject = infer_policy_subject(message)
    if inferred_policy_subject is not None and looks_like_green_channel_free_query(
        message,
        subject=inferred_policy_subject,
    ):
        return "policy_scope_check"
    if callbacks.looks_like_od_policy_query(message):
        return "policy_interpretation"
    if any(
        keyword in message
        for keyword in ("收费", "过路费", "通行费", "免费", "节假日", "跨天", "收费规则")
    ):
        return "policy_interpretation"
    if any(keyword in message for keyword in ("标准", "规范", "口径", "办法", "规定")):
        return "policy_interpretation"
    return "knowledge_query"


def infer_policy_keywords(
    message: str,
    *,
    callbacks: PolicyQueryPolicyCallbacks,
    config: PolicyQueryPolicyConfig,
) -> list[str]:
    """从问题里提取政策检索关键词。"""

    knowledge_support_match = callbacks.match_knowledge_support_query(message)
    if knowledge_support_match is not None:
        return list(knowledge_support_match.keywords)

    subject = infer_policy_subject(message)
    if subject is not None:
        if infer_policy_query_type(message, callbacks=callbacks) == "policy_scope_check":
            return callbacks.deduplicate_strings(
                [
                    subject,
                    f"{subject} 绿通",
                    f"{subject} 鲜活农产品",
                    f"{subject} 鲜活农产品目录",
                ]
            )
        return build_policy_subject_keywords(
            subject=subject,
            message=message,
            callbacks=callbacks,
        )

    od_policy_subject = infer_od_policy_subject(
        message,
        config=config,
        callbacks=callbacks,
    )
    if od_policy_subject is not None:
        return build_policy_subject_keywords(
            subject=od_policy_subject,
            message=message,
            callbacks=callbacks,
        )

    keyword_candidates = (
        "高速过路费",
        "通行费",
        "过路费",
        "免费通行",
        "绿通",
        "绿色通道",
        "鲜活农产品",
        "整车合法装载",
        "装载要求",
        "核定载质量",
        "载重限制",
        "农机通行",
        "跨天",
        "收费规则",
        "免费时段",
        "节假日免费",
        "驶离出口时间",
        "清明节免费",
    )
    return [keyword for keyword in keyword_candidates if keyword in message]


def infer_policy_focus(
    message: str,
    *,
    callbacks: PolicyQueryPolicyCallbacks,
    config: PolicyQueryPolicyConfig,
) -> str | None:
    """推断政策问题的回答焦点。"""

    knowledge_support_match = callbacks.match_knowledge_support_query(message)
    if knowledge_support_match is not None:
        return knowledge_support_match.focus
    if infer_policy_subject(message) is not None and any(
        keyword in message
        for keyword in (
            "绿通",
            "绿色通道",
            "鲜活农产品",
            "目录",
            "范围",
            "属于",
            "算不算",
            "适不适用",
        )
    ):
        return "政策适用范围判断"
    if infer_od_policy_subject(
        message,
        config=config,
        callbacks=callbacks,
    ) is not None and callbacks.looks_like_od_fee_or_free_query(message):
        return "政策资格判断与路线收费说明"
    if callbacks.looks_like_od_policy_query(message):
        return "路线费用与通行政策规则"
    if any(keyword in message for keyword in ("收费", "过路费", "通行费", "免费")):
        return "收费判断"
    if any(keyword in message for keyword in ("标准", "规范", "口径", "办法", "规定")):
        return "政策规则"
    return None


def infer_policy_subject(message: str) -> str | None:
    """提取政策范围或资格判断题中的主体对象。"""

    normalized_message = " ".join(message.strip().split())
    if not normalized_message:
        return None

    suffix_patterns = (
        "还能走绿通吗",
        "还可以走绿通吗",
        "还可不可以走绿通",
        "还能不能走绿通",
        "仍能走绿通吗",
        "仍可以走绿通吗",
        "可以走绿通吗",
        "可不可以走绿通",
        "能不能走绿通",
        "能走绿通吗",
        "还能享受绿色通道吗",
        "还能享受绿通吗",
        "还适用绿通吗",
        "还适不适用绿通",
        "仍适用绿通吗",
        "仍能免费吗",
        "还能免费吗",
        "还可以免费吗",
        "能免费吗",
        "免费吗",
        "走绿通吗",
        "算绿通吗",
        "属于鲜活农产品吗",
        "算鲜活农产品吗",
        "属于鲜活农产品范围吗",
        "在鲜活农产品目录里吗",
        "在鲜活农产品品种目录里吗",
        "在绿色通道目录里吗",
        "适用绿通吗",
        "适不适用绿通",
        "能不能免费",
        "可以免费吗",
    )
    for suffix in suffix_patterns:
        if normalized_message.endswith(suffix):
            candidate = normalized_message[: -len(suffix)].strip("：:，,。？? ")
            candidate = normalize_policy_subject(candidate)
            if candidate:
                return candidate

    patterns = (
        r"(?P<subject>[\u4e00-\u9fffA-Za-z0-9·\-、，,（）()]{1,40})是否属于鲜活农产品(?:品种)?目录",
        r"(?P<subject>[\u4e00-\u9fffA-Za-z0-9·\-、，,（）()]{1,40})是否属于鲜活农产品范围",
        r"(?P<subject>[\u4e00-\u9fffA-Za-z0-9·\-、，,（）()]{1,40})属于不属于鲜活农产品",
        r"(?P<subject>[\u4e00-\u9fffA-Za-z0-9·\-、，,（）()]{1,40})算不算绿通",
        r"(?P<subject>[\u4e00-\u9fffA-Za-z0-9·\-、，,（）()]{1,40})能不能走绿通",
        r"(?P<subject>[\u4e00-\u9fffA-Za-z0-9·\-、，,（）()]{1,40})可不可以走绿通",
    )
    for pattern in patterns:
        match = search(pattern, normalized_message)
        if match is None:
            continue
        candidate = normalize_policy_subject(match.group("subject"))
        if candidate:
            return candidate
    return None


def normalize_policy_subject(value: str) -> str | None:
    """规整政策范围判断中的主体对象。"""

    candidate = value.strip("：:，,。？? ")
    for prefix in (
        "请问",
        "请教",
        "咨询",
        "我想问",
        "我想咨询",
        "帮我看看",
        "帮我查下",
        "帮我查一下",
        "问下",
    ):
        if candidate.startswith(prefix):
            candidate = candidate[len(prefix) :].strip("：:，,。？? ")
            break
    candidate = re_sub(
        r"(还能?|仍能|仍可|还可|还适用|仍适用|还适不适用|是否)$", "", candidate
    ).strip("：:，,。？? ")
    if not candidate or len(candidate) > 40:
        return None
    if any(keyword in candidate for keyword in ("收费站", "服务区", "路线")):
        return None
    return candidate


def infer_od_policy_subject(
    message: str,
    *,
    config: PolicyQueryPolicyConfig,
    callbacks: PolicyQueryPolicyCallbacks,
) -> str | None:
    """提取 OD 政策收费问题中的车辆/货物主体。"""

    if not callbacks.looks_like_od_policy_query(message):
        return None

    normalized_message = " ".join(message.strip().split())
    if not normalized_message:
        return None

    if "从" in normalized_message:
        candidate = normalized_message.rsplit("从", maxsplit=1)[0].strip("：:，,。？? ")
        normalized_candidate = normalize_od_policy_subject(
            candidate,
            config=config,
        )
        if normalized_candidate:
            return normalized_candidate

    for pattern in config.od_route_patterns:
        match = pattern.search(normalized_message)
        if match is None or match.start() <= 0:
            continue
        candidate = normalized_message[: match.start()].strip("：:，,。？? ")
        normalized_candidate = normalize_od_policy_subject(
            candidate,
            config=config,
        )
        if normalized_candidate:
            return normalized_candidate
    return None


def normalize_od_policy_subject(
    value: str,
    *,
    config: PolicyQueryPolicyConfig,
) -> str | None:
    """规整 OD 政策收费问题中的主体对象。"""

    candidate = value.strip("：:，,。？? ")
    while True:
        trimmed = candidate
        for prefix in config.od_policy_subject_prefixes:
            if trimmed.startswith(prefix) and len(trimmed) > len(prefix):
                trimmed = trimmed[len(prefix) :].strip("：:，,。？? ")
                break
        if trimmed == candidate:
            break
        candidate = trimmed

    candidate = re_sub(r"^(把|将)", "", candidate).strip("：:，,。？? ")
    candidate = re_sub(r"(上高速|走高速|跑高速|通行|过路)$", "", candidate).strip("：:，,。？? ")
    if not candidate or len(candidate) > 40:
        return None
    if candidate in config.od_policy_generic_subjects:
        return None
    if any(keyword in candidate for keyword in ("收费站", "服务区", "路线", "到宁波", "到杭州")):
        return None
    return candidate


def build_policy_subject_keywords(
    *,
    subject: str,
    message: str,
    callbacks: PolicyQueryPolicyCallbacks,
) -> list[str]:
    """基于主体对象扩展更有辨识度的知识库检索关键词。"""

    keyword_candidates = [
        subject,
        f"{subject} 免费通行",
        f"{subject} 免收通行费",
        f"{subject} 通行费",
        f"{subject} 收费标准",
    ]
    if any(keyword in message for keyword in ("目录", "范围", "属于", "算不算")):
        keyword_candidates.extend(
            [
                f"{subject} 属于 鲜活农产品 范围",
                f"{subject} 不属于 鲜活农产品 范围",
                f"{subject} 鲜活农产品 目录",
            ]
        )
    if any(keyword in message for keyword in ("绿通", "绿色通道", "鲜活农产品")):
        keyword_candidates.extend(
            [
                f"{subject} 绿通",
                f"{subject} 鲜活农产品",
                f"{subject} 鲜活农产品目录",
            ]
        )
    if any(keyword in subject for keyword in ("收割机", "插秧机", "农机")):
        keyword_candidates.extend(
            [
                "联合收割机 跨区作业 免费通行",
                "联合收割机 插秧机 跨区作业 通行服务保障",
                "运输联合收割机 免交通行费",
                "联合收割机 作业证 免费通行",
            ]
        )
    if "集装箱" in subject:
        keyword_candidates.extend(
            [
                "国际标准集装箱运输车辆 优惠预约通行",
                "集装箱运输车辆 通行费 优惠",
            ]
        )
    return callbacks.deduplicate_strings(keyword_candidates)


def looks_like_green_channel_free_query(message: str, *, subject: str) -> bool:
    """判断“免费吗”是否更接近绿通适用范围判断。"""

    normalized_message = message.strip()
    normalized_subject = subject.strip()
    if not normalized_message or not normalized_subject:
        return False
    if not any(
        keyword in normalized_message
        for keyword in ("免费吗", "能免费吗", "可以免费吗", "能不能免费", "免收通行费", "免通行费")
    ):
        return False
    if any(
        keyword in normalized_message
        for keyword in (
            "节假日",
            "春节",
            "清明",
            "五一",
            "端午",
            "中秋",
            "国庆",
            "拖车",
            "救援",
            "ETC",
            "收费站",
            "服务区",
        )
    ):
        return False
    if any(
        keyword in normalized_subject for keyword in ("客车", "货车", "高速", "收费站", "服务区")
    ):
        return False
    return True
