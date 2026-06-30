"""施工计划查询时间范围解析。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from app.core.logger import get_logger

LOGGER = get_logger(__name__)
SHANGHAI_TIMEZONE = timezone(timedelta(hours=8), name="Asia/Shanghai")
_DATE_PATTERN = re.compile(
    r"(?:(?P<year>\d{4})年)?"
    r"(?P<month>\d{1,2}|[一二两三四五六七八九十]{1,3})\s*(?:月|[./-])\s*"
    r"(?P<day>\d{1,2}|[一二两三四五六七八九十]{1,3})\s*(?:日|号)?"
)
_SAME_MONTH_DATE_RANGE_PATTERN = re.compile(
    r"(?:(?P<year>\d{4})年)?"
    r"(?P<month>\d{1,2}|[一二两三四五六七八九十]{1,3})\s*月\s*"
    r"(?P<start_day>\d{1,2}|[一二两三四五六七八九十]{1,3})\s*(?:日|号)?"
    r"\s*(?:至|到|~|—|-|～)\s*"
    r"(?P<end_day>\d{1,2}|[一二两三四五六七八九十]{1,3})\s*(?:日|号)"
)
_DATE_RANGE_CONNECTOR_PATTERN = re.compile(r"^\s*(?:至|到|~|—|-|～)\s*$")
_RELATIVE_DAY_PATTERN = re.compile(
    r"(?P<days>\d+|[一二两三四五六七八九十百]{1,5})\s*天(?P<direction>前|后)"
)
_CHINESE_DIGITS = {
    "零": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
_RELATIVE_DAY_OFFSETS = (
    ("大后天", 3),
    ("后天", 2),
    ("明天", 1),
    ("今天", 0),
    ("当前", 0),
    ("现在", 0),
    ("昨日", -1),
    ("昨天", -1),
    ("大前天", -3),
    ("前天", -2),
)


@dataclass(frozen=True, slots=True)
class ConstructionTimeRange:
    """施工计划查询使用的半开时间区间。"""

    start_time: datetime
    end_time: datetime
    source_text: str
    used_default: bool = False


def resolve_construction_time_range(
    message: str,
    *,
    now: datetime | None = None,
) -> ConstructionTimeRange:
    """将常见中文时间表达转换为上海时区绝对区间。"""

    current = _normalize_now(now)
    today = current.date()
    explicit_range = _resolve_explicit_date_range(message, today)
    if explicit_range is not None:
        return _log_resolved_time_range(message, explicit_range, "explicit_range")

    explicit_date = _resolve_explicit_date(message, today)
    if explicit_date is not None:
        return _log_resolved_time_range(message, explicit_date, "explicit_date")

    if "未来三天" in message:
        return _log_resolved_time_range(
            message,
            _date_range(today, today + timedelta(days=3), "未来三天"),
            "future_range",
        )
    if any(token in message for token in ("未来七天", "未来一周")):
        return _log_resolved_time_range(
            message,
            _date_range(today, today + timedelta(days=7), "未来七天"),
            "future_range",
        )
    if "下周" in message:
        next_monday = today + timedelta(days=7 - today.weekday())
        return _log_resolved_time_range(
            message,
            _date_range(next_monday, next_monday + timedelta(days=7), "下周"),
            "week_range",
        )
    if "本周" in message:
        monday = today - timedelta(days=today.weekday())
        return _log_resolved_time_range(
            message,
            _date_range(monday, monday + timedelta(days=7), "本周"),
            "week_range",
        )
    if "周末" in message:
        saturday = today + timedelta(days=(5 - today.weekday()) % 7)
        return _log_resolved_time_range(
            message,
            _date_range(saturday, saturday + timedelta(days=2), "周末"),
            "weekend_range",
        )
    if "本月" in message:
        month_start = today.replace(day=1)
        next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
        return _log_resolved_time_range(
            message,
            _date_range(month_start, next_month, "本月"),
            "month_range",
        )

    relative_date = _resolve_relative_date(message, today)
    if relative_date is not None:
        return _log_resolved_time_range(message, relative_date, "relative_date")
    default_range = ConstructionTimeRange(
        *_date_bounds(today, today + timedelta(days=1)),
        source_text="今天",
        used_default=True,
    )
    return _log_resolved_time_range(message, default_range, "default_today")


def _log_resolved_time_range(
    message: str,
    time_range: ConstructionTimeRange,
    resolution_type: str,
) -> ConstructionTimeRange:
    LOGGER.info(
        "施工计划时间解析完成: source_text=%s resolution_type=%s used_default=%s "
        "start_time=%s end_time=%s query=%s",
        time_range.source_text,
        resolution_type,
        time_range.used_default,
        time_range.start_time.isoformat(),
        time_range.end_time.isoformat(),
        message,
    )
    return time_range


def _normalize_now(now: datetime | None) -> datetime:
    current = now or datetime.now(tz=SHANGHAI_TIMEZONE)
    if current.tzinfo is None:
        return current.replace(tzinfo=SHANGHAI_TIMEZONE)
    return current.astimezone(SHANGHAI_TIMEZONE)


def _resolve_explicit_date_range(message: str, today: date) -> ConstructionTimeRange | None:
    same_month_range = _resolve_same_month_date_range(message, today)
    if same_month_range is not None:
        return same_month_range

    matches = list(_DATE_PATTERN.finditer(message))
    if len(matches) < 2:
        return None
    first_match, second_match = matches[0], matches[1]
    connector_text = message[first_match.end() : second_match.start()]
    if _DATE_RANGE_CONNECTOR_PATTERN.match(connector_text) is None:
        return None

    start = _date_from_match(today, first_match)
    end = _date_from_match(today, second_match)
    if start is None or end is None:
        return None
    if end < start:
        end = end.replace(year=end.year + 1)
    return _date_range(
        start,
        end + timedelta(days=1),
        message[first_match.start() : second_match.end()],
    )


def _resolve_same_month_date_range(message: str, today: date) -> ConstructionTimeRange | None:
    range_match = _SAME_MONTH_DATE_RANGE_PATTERN.search(message)
    if range_match is None:
        return None
    year = _parse_int(range_match["year"]) or today.year
    month = _parse_int(range_match["month"])
    start_day = _parse_int(range_match["start_day"])
    end_day = _parse_int(range_match["end_day"])
    if month is None or start_day is None or end_day is None:
        return None
    start = _replace_month_day(today, year, month, start_day)
    end = _replace_month_day(today, year, month, end_day)
    if start is None or end is None:
        return None
    if end < start:
        end = end.replace(year=end.year + 1)
    return _date_range(start, end + timedelta(days=1), range_match[0])


def _resolve_explicit_date(message: str, today: date) -> ConstructionTimeRange | None:
    date_match = _DATE_PATTERN.search(message)
    if date_match is None:
        return None
    target = _date_from_match(today, date_match)
    if target is None:
        return None
    if target < today and "明年" in message:
        target = target.replace(year=target.year + 1)
    return _date_range(target, target + timedelta(days=1), date_match[0])


def _resolve_relative_date(message: str, today: date) -> ConstructionTimeRange | None:
    day_match = _RELATIVE_DAY_PATTERN.search(message)
    if day_match is not None:
        days = _parse_int(day_match["days"])
        if days is not None:
            offset = days if day_match["direction"] == "后" else -days
            target = today + timedelta(days=offset)
            return _date_range(target, target + timedelta(days=1), day_match[0])

    for token, offset in _RELATIVE_DAY_OFFSETS:
        if token in message:
            target = today + timedelta(days=offset)
            return _date_range(target, target + timedelta(days=1), token)
    return None


def _date_from_match(current_date: date, match: re.Match[str]) -> date | None:
    year = _parse_int(match["year"]) or current_date.year
    month = _parse_int(match["month"])
    day = _parse_int(match["day"])
    if month is None or day is None:
        return None
    return _replace_month_day(current_date, year, month, day)


def _replace_month_day(current_date: date, year: int, month: int, day: int) -> date | None:
    try:
        return current_date.replace(year=year, month=month, day=day)
    except ValueError:
        return None


def _parse_int(value: str | None) -> int | None:
    if value is None:
        return None
    if value.isdigit():
        return int(value)
    if value == "十":
        return 10
    if "百" in value:
        return _parse_hundred(value)
    if "十" in value:
        return _parse_ten(value)
    return _CHINESE_DIGITS.get(value)


def _parse_hundred(value: str) -> int | None:
    prefix, _, suffix = value.partition("百")
    hundred = _CHINESE_DIGITS.get(prefix, 1 if prefix == "" else -1)
    if hundred < 0:
        return None
    suffix_value = _parse_int(suffix) if suffix else 0
    if suffix_value is None:
        return None
    return hundred * 100 + suffix_value


def _parse_ten(value: str) -> int | None:
    prefix, _, suffix = value.partition("十")
    ten = _CHINESE_DIGITS.get(prefix, 1 if prefix == "" else -1)
    if ten < 0:
        return None
    suffix_value = _CHINESE_DIGITS.get(suffix, 0 if suffix == "" else -1)
    if suffix_value < 0:
        return None
    return ten * 10 + suffix_value


def _date_range(start_date: date, end_date: date, source_text: str) -> ConstructionTimeRange:
    start_time, end_time = _date_bounds(start_date, end_date)
    return ConstructionTimeRange(start_time, end_time, source_text)


def _date_bounds(start_date: date, end_date: date) -> tuple[datetime, datetime]:
    return (
        datetime.combine(start_date, time.min, tzinfo=SHANGHAI_TIMEZONE),
        datetime.combine(end_date, time.min, tzinfo=SHANGHAI_TIMEZONE),
    )
