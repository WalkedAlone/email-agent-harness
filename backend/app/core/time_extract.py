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

_TZ_OFFSETS = {
    "UTC": 0,
    "GMT": 0,
    "EST": -300,
    "EDT": -240,
    "MST": -420,
    "MDT": -360,
    "PST": -480,
    "PDT": -420,
    "CET": 60,
    "CEST": 120,
    "BST": 60,
    "JST": 540,
    "KST": 540,
    "AEST": 600,
    "ACST": 570,
    "AWST": 480,
}
_TZ_ABBR_RE = re.compile(
    r"\s*(?:(UTC|GMT)(?:\s*([+-])\s*(\d{1,2})(?::?(\d{2}))?)?|"
    r"(EST|EDT|MST|MDT|PST|PDT|CET|CEST|BST|JST|KST|AEST|ACST|AWST))\b",
    re.IGNORECASE,
)
_RELATIVE_DURATION_EN_RE = re.compile(
    r"\b(?:in|after)\s+(\d{1,3})\s*(minutes?|mins?|hours?|hrs?|days?|weeks?)\b"
    r"|\b(\d{1,3})\s*(minutes?|mins?|hours?|hrs?|days?|weeks?)\s+from\s+now\b",
    re.IGNORECASE,
)
_RELATIVE_DURATION_CN_RE = re.compile(
    r"(半|\d{1,3}|[一二两三四五六七八九十]{1,3})\s*(分钟|小时|钟头|天|周|星期)\s*(?:后|之后|以后)"
)
_RANGE_SEPARATOR_RE = re.compile(r"\s*(?:-|–|—|~|～|至|到|to|until|/)\s*", re.IGNORECASE)
_DURATION_MINUTES = {
    "minute": 1,
    "minutes": 1,
    "min": 1,
    "mins": 1,
    "hour": 60,
    "hours": 60,
    "hr": 60,
    "hrs": 60,
    "day": 1440,
    "days": 1440,
    "week": 10080,
    "weeks": 10080,
    "分钟": 1,
    "小时": 60,
    "钟头": 60,
    "天": 1440,
    "周": 10080,
    "星期": 10080,
}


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


def _parse_iso_match(match: re.Match[str], local_tz: timezone) -> datetime | None:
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
        return None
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


def _timezone_after(text: str, end_pos: int) -> timezone | None:
    match = _TZ_ABBR_RE.match(text, end_pos)
    if match is None:
        return None
    if match.group(1):
        minutes = 0
        if match.group(2):
            sign = 1 if match.group(2) == "+" else -1
            minutes = sign * (int(match.group(3)) * 60 + int(match.group(4) or 0))
        return timezone(timedelta(minutes=minutes))
    abbr = (match.group(5) or "").upper()
    offset = _TZ_OFFSETS.get(abbr)
    return timezone(timedelta(minutes=offset)) if offset is not None else None


def _match_relative_duration(text: str, anchor_local: datetime) -> datetime | None:
    candidates: list[tuple[int, float]] = []
    match = _RELATIVE_DURATION_EN_RE.search(text)
    if match is not None:
        amount_raw = match.group(1) or match.group(3)
        unit_raw = match.group(2) or match.group(4) or ""
        minutes = _DURATION_MINUTES.get(unit_raw.lower())
        if amount_raw and minutes:
            candidates.append((match.start(), int(amount_raw) * minutes))
    match = _RELATIVE_DURATION_CN_RE.search(text)
    if match is not None:
        amount = 0.5 if match.group(1) == "半" else _cn_hour(match.group(1))
        minutes = _DURATION_MINUTES.get(match.group(2))
        if amount is not None and minutes:
            candidates.append((match.start(), amount * minutes))
    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0])
    return (anchor_local + timedelta(minutes=candidates[0][1])).astimezone(UTC)


def _resolve_datetime(
    text: str,
    reference: datetime | None,
    *,
    default_hour: int,
    default_minute: int,
    offset_minutes: int,
) -> tuple[datetime | None, datetime | None]:
    normalized = _normalize(text)
    if not normalized.strip():
        return None, None
    local_tz = timezone(timedelta(minutes=offset_minutes))

    iso_matches = list(_ISO_DATETIME_RE.finditer(normalized))
    if iso_matches:
        first = _parse_iso_match(iso_matches[0], local_tz)
        if first is not None:
            if len(iso_matches) > 1:
                between = normalized[iso_matches[0].end() : iso_matches[1].start()]
                if _RANGE_SEPARATOR_RE.fullmatch(between):
                    second = _parse_iso_match(iso_matches[1], local_tz)
                    if second is not None and second > first:
                        return first, second
            return first, None

    anchor = reference or datetime.now(UTC)
    if anchor.tzinfo is None:
        anchor = anchor.replace(tzinfo=UTC)
    anchor_local = anchor.astimezone(local_tz)

    relative = _match_relative_duration(normalized, anchor_local)
    if relative is not None:
        return relative, None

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

    chosen_time_idx: int | None = None
    if time_candidates:
        if chosen_span is not None:
            for idx, (_hour, _minute, time_start, _time_end) in enumerate(time_candidates):
                if time_start >= chosen_span[1] - 1 and time_start - chosen_span[1] <= 45:
                    chosen_time_idx = idx
                    break
        if chosen_time_idx is None:
            chosen_time_idx = 0

    if chosen_date is None and chosen_time_idx is None:
        return None, None
    implicit_date = chosen_date is None
    if chosen_date is None:
        chosen_date = anchor_local.date()

    if chosen_time_idx is None:
        hour, minute = default_hour, default_minute
        time_end = 0
        start_tz = local_tz
    else:
        hour, minute, _time_start, time_end = time_candidates[chosen_time_idx]
        start_tz = _timezone_after(normalized, time_end) or local_tz

    local_start = datetime.combine(chosen_date, time(hour, minute), tzinfo=start_tz)
    if implicit_date and chosen_time_idx is not None and local_start < anchor_local:
        chosen_date = chosen_date + timedelta(days=1)
        local_start = datetime.combine(chosen_date, time(hour, minute), tzinfo=start_tz)

    end_value: datetime | None = None
    if chosen_time_idx is not None:
        for idx in range(chosen_time_idx + 1, len(time_candidates)):
            end_hour, end_minute, end_start, end_time_end = time_candidates[idx]
            between = normalized[time_end:end_start]
            if _RANGE_SEPARATOR_RE.fullmatch(between):
                end_tz = _timezone_after(normalized, end_time_end) or start_tz
                local_end = datetime.combine(
                    chosen_date, time(end_hour, end_minute), tzinfo=end_tz
                )
                if local_end <= local_start:
                    if end_hour < 12:
                        shifted = local_end + timedelta(hours=12)
                        local_end = (
                            shifted if shifted > local_start else local_end + timedelta(days=1)
                        )
                    else:
                        local_end = local_end + timedelta(days=1)
                end_value = local_end.astimezone(UTC)
                break

    return local_start.astimezone(UTC), end_value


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

    start, _end = _resolve_datetime(
        text,
        reference,
        default_hour=default_hour,
        default_minute=default_minute,
        offset_minutes=offset_minutes,
    )
    return start


def extract_datetime_range(
    text: str,
    reference: datetime | None = None,
    *,
    default_hour: int = 18,
    default_minute: int = 0,
    offset_minutes: int = 480,
) -> tuple[datetime | None, datetime | None]:
    """Return ``(start, end)`` for the primary date/time (or time range) in ``text``."""

    return _resolve_datetime(
        text,
        reference,
        default_hour=default_hour,
        default_minute=default_minute,
        offset_minutes=offset_minutes,
    )
