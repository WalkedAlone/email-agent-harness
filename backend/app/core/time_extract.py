"""Heuristic extraction of deadlines and meeting times from email text.

This module is intentionally dependency-free and deterministic. It resolves
common absolute and relative date/time expressions (English and Chinese)
against a reference time (usually the email's sent time) interpreted in a
fixed local timezone offset, and returns timezone-aware UTC datetimes.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta, timezone

_MONTHS = {
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}

_WEEKDAYS_EN = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "tues": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}

_WEEKDAYS_CN = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}

_CN_DIGITS = {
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

_FULLWIDTH_TRANSLATION = str.maketrans("０１２３４５６７８９：／", "0123456789:/")

_MONTH_PATTERN = "|".join(sorted(_MONTHS, key=len, reverse=True))
_WEEKDAY_PATTERN = "|".join(sorted(_WEEKDAYS_EN, key=len, reverse=True))

_ISO_DATETIME_RE = re.compile(
    r"(?<!\d)(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?\s*(Z|[+-]\d{2}:?\d{2})?(?!\d)",
    re.IGNORECASE,
)
_FULL_DATE_RE = re.compile(
    r"(?<!\d)(\d{4})\s*(?:年|[-/.])\s*(\d{1,2})\s*(?:月|[-/.])\s*(\d{1,2})\s*[日号]?"
)
_MONTH_DAY_CN_RE = re.compile(r"(?<!\d)(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]?")
_MONTH_DAY_EN_RE = re.compile(
    rf"\b({_MONTH_PATTERN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s*(\d{{4}}))?\b",
    re.IGNORECASE,
)
_DAY_MONTH_EN_RE = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_PATTERN})\.?(?:,?\s*(\d{{4}}))?\b",
    re.IGNORECASE,
)
_RELATIVE_CN_RE = re.compile(r"大后天|后天|明天|明日|今天|今日|今晚")
_RELATIVE_EN_RE = re.compile(r"\b(today|tonight|tomorrow)\b", re.IGNORECASE)
_WEEKDAY_CN_RE = re.compile(r"(下下|下|本|这)?(?:周|星期|礼拜)([一二三四五六日天])")
_WEEKDAY_EN_RE = re.compile(
    rf"\b(?:(this|next)\s+)?({_WEEKDAY_PATTERN})\b",
    re.IGNORECASE,
)
_COLON_TIME_RE = re.compile(
    r"(上午|早上|早晨|凌晨|中午|下午|傍晚|晚上|今晚|夜间)?\s*"
    r"(\d{1,2}|[一二两三四五六七八九十]{1,3})\s*:\s*(\d{2})"
    r"(?:\s*(a\.?m\.?|p\.?m\.?))?",
    re.IGNORECASE,
)
_CN_POINT_TIME_RE = re.compile(
    r"(上午|早上|早晨|凌晨|中午|下午|傍晚|晚上|今晚|夜间)?\s*"
    r"(\d{1,2}|[一二两三四五六七八九十]{1,3})\s*(?:点|时)"
    r"(?:\s*(半)|:?\s*(\d{1,2})\s*分?)?"
)
_AMPM_TIME_RE = re.compile(
    r"\b(\d{1,2})(?:\s*:\s*(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)\b",
    re.IGNORECASE,
)

_RELATIVE_CN_OFFSETS = {"今天": 0, "今日": 0, "今晚": 0, "明天": 1, "明日": 1, "后天": 2, "大后天": 3}


def _normalize(text: str) -> str:
    return (text or "").translate(_FULLWIDTH_TRANSLATION)


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _cn_hour(token: str) -> int | None:
    token = token.strip()
    if token.isdigit():
        return int(token)
    if not token or any(ch not in _CN_DIGITS and ch != "十" for ch in token):
        return None
    if "十" not in token:
        if len(token) != 1:
            return None
        return _CN_DIGITS.get(token)
    left, _, right = token.partition("十")
    tens = 1 if left == "" else _CN_DIGITS.get(left)
    ones = 0 if right == "" else _CN_DIGITS.get(right)
    if tens is None or ones is None:
        return None
    return tens * 10 + ones


def _adjust_hour(hour: int, period: str | None, ampm: str | None) -> int | None:
    suffix = (ampm or "").lower().replace(".", "")
    period = (period or "").strip()
    if suffix == "pm" and 1 <= hour < 12:
        hour += 12
    elif suffix == "am" and hour == 12:
        hour = 0
    elif not suffix:
        if period in {"下午", "傍晚", "晚上", "今晚", "夜间"} and 1 <= hour < 12:
            hour += 12
        elif period == "中午" and 1 <= hour <= 6:
            hour += 12
        elif period == "凌晨" and hour == 12:
            hour = 0
    if not 0 <= hour <= 23:
        return None
    return hour


def _find_dates(text: str, reference_date: date) -> list[tuple[date, int, int]]:
    candidates: list[tuple[date, int, int]] = []

    def add(value: date | None, start: int, end: int) -> None:
        if value is None:
            return
        for _existing, ex_start, ex_end in candidates:
            if not (end <= ex_start or start >= ex_end):
                return
        candidates.append((value, start, end))

    for match in _FULL_DATE_RE.finditer(text):
        add(
            _safe_date(int(match.group(1)), int(match.group(2)), int(match.group(3))),
            match.start(),
            match.end(),
        )

    for match in _MONTH_DAY_CN_RE.finditer(text):
        prefix = text[max(0, match.start() - 6) : match.start()]
        if re.search(r"\d{4}\s*年\s*$", prefix):
            continue
        month, day = int(match.group(1)), int(match.group(2))
        value = _safe_date(reference_date.year, month, day)
        if value is not None and (reference_date - value).days > 30:
            value = _safe_date(reference_date.year + 1, month, day) or value
        add(value, match.start(), match.end())

    for match in _MONTH_DAY_EN_RE.finditer(text):
        month = _MONTHS.get(match.group(1).lower())
        if month is None:
            continue
        day = int(match.group(2))
        year = int(match.group(3)) if match.group(3) else reference_date.year
        value = _safe_date(year, month, day)
        if value is not None and not match.group(3) and (reference_date - value).days > 30:
            value = _safe_date(year + 1, month, day) or value
        add(value, match.start(), match.end())

    for match in _DAY_MONTH_EN_RE.finditer(text):
        month = _MONTHS.get(match.group(2).lower())
        if month is None:
            continue
        day = int(match.group(1))
        year = int(match.group(3)) if match.group(3) else reference_date.year
        value = _safe_date(year, month, day)
        if value is not None and not match.group(3) and (reference_date - value).days > 30:
            value = _safe_date(year + 1, month, day) or value
        add(value, match.start(), match.end())

    for match in _RELATIVE_CN_RE.finditer(text):
        offset = _RELATIVE_CN_OFFSETS.get(match.group(0), 0)
        add(reference_date + timedelta(days=offset), match.start(), match.end())

    for match in _RELATIVE_EN_RE.finditer(text):
        offset = 1 if match.group(1).lower() == "tomorrow" else 0
        add(reference_date + timedelta(days=offset), match.start(), match.end())

    monday = reference_date - timedelta(days=reference_date.weekday())
    for match in _WEEKDAY_CN_RE.finditer(text):
        prefix = match.group(1) or ""
        target = monday + timedelta(days=_WEEKDAYS_CN[match.group(2)])
        if prefix == "下":
            target += timedelta(days=7)
        elif prefix == "下下":
            target += timedelta(days=14)
        elif prefix in {"本", "这"}:
            pass
        elif target < reference_date:
            target += timedelta(days=7)
        add(target, match.start(), match.end())

    for match in _WEEKDAY_EN_RE.finditer(text):
        prefix = (match.group(1) or "").lower()
        target = monday + timedelta(days=_WEEKDAYS_EN[match.group(2).lower()])
        if prefix == "next":
            target += timedelta(days=7)
        elif prefix != "this" and target < reference_date:
            target += timedelta(days=7)
        add(target, match.start(), match.end())

    candidates.sort(key=lambda item: item[1])
    return candidates


def _find_times(text: str) -> list[tuple[int, int, int, int]]:
    candidates: list[tuple[int, int, int, int]] = []

    def add(hour: int | None, minute: int, start: int, end: int) -> None:
        if hour is None or not (0 <= minute <= 59):
            return
        for _h, _m, ex_start, ex_end in candidates:
            if not (end <= ex_start or start >= ex_end):
                return
        candidates.append((hour, minute, start, end))

    for match in _COLON_TIME_RE.finditer(text):
        raw_hour = match.group(2)
        hour = _cn_hour(raw_hour) if raw_hour.isdigit() else _cn_hour(raw_hour)
        if hour is None:
            continue
        adjusted = _adjust_hour(hour, match.group(1), match.group(4))
        add(adjusted, int(match.group(3)), match.start(), match.end())

    for match in _AMPM_TIME_RE.finditer(text):
        hour = int(match.group(1))
        minute = int(match.group(2)) if match.group(2) else 0
        adjusted = _adjust_hour(hour, None, match.group(3))
        add(adjusted, minute, match.start(), match.end())

    for match in _CN_POINT_TIME_RE.finditer(text):
        raw_hour = match.group(2)
        hour = _cn_hour(raw_hour)
        if hour is None:
            continue
        adjusted = _adjust_hour(hour, match.group(1), None)
        if match.group(3):
            minute = 30
        elif match.group(4):
            minute = int(match.group(4))
        else:
            minute = 0
        add(adjusted, minute, match.start(), match.end())

    candidates.sort(key=lambda item: item[2])
    return candidates


def _match_iso_datetime(text: str, local_tz: timezone) -> datetime | None:
    for match in _ISO_DATETIME_RE.finditer(text):
        try:
            value = datetime(
                int(match.group(1)),
                int(match.group(2)),
                int(match.group(3)),
                int(match.group(4)),
                int(match.group(5)),
                int(match.group(6) or 0),
                tzinfo=local_tz,
            )
        except ValueError:
            continue
        zone = match.group(7)
        if zone:
            if zone.upper() == "Z":
                value = value.replace(tzinfo=UTC)
            else:
                sign = 1 if zone[0] == "+" else -1
                digits = zone[1:].replace(":", "")
                offset = timedelta(hours=int(digits[:2]), minutes=int(digits[2:4]))
                value = value.replace(tzinfo=timezone(sign * offset))
        return value.astimezone(UTC)
    return None


def extract_datetime(
    text: str,
    reference: datetime | None = None,
    *,
    default_hour: int = 18,
    default_minute: int = 0,
    offset_minutes: int = 480,
) -> datetime | None:
    """Return the most likely absolute datetime mentioned in ``text`` (UTC).

    ``reference`` is used as the anchor for relative expressions such as
    "tomorrow", "tomorrow at 10:00", "by Friday" or "下周三下午五点". When a date
    is found without a time the ``default_hour``/``default_minute`` are used.
    """

    normalized = _normalize(text)
    if not normalized.strip():
        return None
    local_tz = timezone(timedelta(minutes=offset_minutes))
    explicit = _match_iso_datetime(normalized, local_tz)
    if explicit is not None:
        return explicit

    anchor = reference or datetime.now(UTC)
    if anchor.tzinfo is None:
        anchor = anchor.replace(tzinfo=UTC)
    anchor_local = anchor.astimezone(local_tz)

    date_candidates = _find_dates(normalized, anchor_local.date())
    time_candidates = _find_times(normalized)

    chosen_date: date | None = None
    chosen_span: tuple[int, int] | None = None
    for value, start, end in date_candidates:
        has_adjacent_time = any(
            time_start >= end - 1 and time_start - end <= 45
            for _h, _m, time_start, _time_end in time_candidates
        )
        if has_adjacent_time:
            chosen_date = value
            chosen_span = (start, end)
            break
    if chosen_date is None and date_candidates:
        chosen_date = date_candidates[0][0]
        chosen_span = (date_candidates[0][1], date_candidates[0][2])

    chosen_time: tuple[int, int] | None = None
    if time_candidates:
        if chosen_span is not None:
            for hour, minute, time_start, _time_end in time_candidates:
                if time_start >= chosen_span[1] - 1 and time_start - chosen_span[1] <= 45:
                    chosen_time = (hour, minute)
                    break
        if chosen_time is None:
            chosen_time = (time_candidates[0][0], time_candidates[0][1])

    if chosen_date is None and chosen_time is None:
        return None
    if chosen_date is None:
        chosen_date = anchor_local.date()
    if chosen_time is None:
        chosen_time = (default_hour, default_minute)

    local_value = datetime.combine(
        chosen_date, time(chosen_time[0], chosen_time[1]), tzinfo=local_tz
    )
    return local_value.astimezone(UTC)
