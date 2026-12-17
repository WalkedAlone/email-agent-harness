from __future__ import annotations

from datetime import UTC, datetime

from app.core.time_extract import extract_datetime, extract_datetime_range

# Monday 2026-12-14 08:00 UTC == Monday 2026-12-14 16:00 in UTC+8.
REF = datetime(2026, 12, 14, 8, 0, tzinfo=UTC)


def test_extract_datetime_english_relative_and_absolute_times():
    assert extract_datetime("The quarterly review is tomorrow at 10:00.", REF) == datetime(
        2026, 12, 15, 2, 0, tzinfo=UTC
    )
    assert extract_datetime("The deadline is 5pm today.", REF) == datetime(
        2026, 12, 14, 9, 0, tzinfo=UTC
    )
    assert extract_datetime("Please confirm by Friday.", REF) == datetime(
        2026, 12, 18, 10, 0, tzinfo=UTC
    )
    assert extract_datetime("Let's meet on Dec 20 at 9:30 am.", REF) == datetime(
        2026, 12, 20, 1, 30, tzinfo=UTC
    )


def test_extract_datetime_chinese_relative_dates_and_times():
    assert extract_datetime("请于明天下午五点前提交报告", REF) == datetime(
        2026, 12, 15, 9, 0, tzinfo=UTC
    )
    assert extract_datetime("下周三上午10:30开会", REF) == datetime(
        2026, 12, 23, 2, 30, tzinfo=UTC
    )
    assert extract_datetime("请在12月20日前提交", REF, default_hour=18) == datetime(
        2026, 12, 20, 10, 0, tzinfo=UTC
    )
    assert extract_datetime("明天１０：００开会", REF) == datetime(
        2026, 12, 15, 2, 0, tzinfo=UTC
    )


def test_extract_datetime_iso_strings_and_timezone_offsets():
    assert extract_datetime("Meeting at 2026-12-14T15:30:00Z", REF) == datetime(
        2026, 12, 14, 15, 30, tzinfo=UTC
    )
    assert extract_datetime("Meeting at 2026-12-14T15:30:00+09:00", REF) == datetime(
        2026, 12, 14, 6, 30, tzinfo=UTC
    )
    assert extract_datetime("Meeting 2026-12-16 14:00", REF) == datetime(
        2026, 12, 16, 6, 0, tzinfo=UTC
    )
    assert extract_datetime("Call tomorrow at 10:00", REF, offset_minutes=0) == datetime(
        2026, 12, 15, 10, 0, tzinfo=UTC
    )


def test_extract_datetime_returns_none_without_temporal_expression():
    assert extract_datetime("Thanks for the update, regards.", REF) is None
    assert extract_datetime("", REF) is None


def test_extract_datetime_range_supports_explicit_end_times():
    assert extract_datetime_range("明天10:00-11:30开会", REF) == (
        datetime(2026, 12, 15, 2, 0, tzinfo=UTC),
        datetime(2026, 12, 15, 3, 30, tzinfo=UTC),
    )
    assert extract_datetime_range("今天下午三点到五点评审", REF) == (
        datetime(2026, 12, 14, 7, 0, tzinfo=UTC),
        datetime(2026, 12, 14, 9, 0, tzinfo=UTC),
    )
    assert extract_datetime_range(
        "Slot 2026-12-14T10:00:00Z/2026-12-14T11:30:00Z", REF
    ) == (
        datetime(2026, 12, 14, 10, 0, tzinfo=UTC),
        datetime(2026, 12, 14, 11, 30, tzinfo=UTC),
    )
    assert extract_datetime_range("No date here", REF) == (None, None)


def test_extract_datetime_rolls_past_time_only_forward_and_understands_timezones():
    assert extract_datetime("At 3pm please call", REF) == datetime(
        2026, 12, 15, 7, 0, tzinfo=UTC
    )
    assert extract_datetime("Meeting 3pm EST tomorrow", REF) == datetime(
        2026, 12, 15, 20, 0, tzinfo=UTC
    )
    assert extract_datetime("Call at 15:00 UTC+8 tomorrow", REF) == datetime(
        2026, 12, 15, 7, 0, tzinfo=UTC
    )


def test_extract_datetime_relative_durations():
    assert extract_datetime("Let's talk in 2 hours.", REF) == datetime(
        2026, 12, 14, 10, 0, tzinfo=UTC
    )
    assert extract_datetime("两小时后提醒我", REF) == datetime(
        2026, 12, 14, 10, 0, tzinfo=UTC
    )
    assert extract_datetime("半小时后开会", REF) == datetime(
        2026, 12, 14, 8, 30, tzinfo=UTC
    )


def test_parse_datetime_treats_naive_llm_values_as_local_timezone():
    from app.services.extraction_service import _parse_datetime

    assert _parse_datetime("2026-12-18T17:00:00", 480) == datetime(
        2026, 12, 18, 9, 0, tzinfo=UTC
    )
    assert _parse_datetime("2026-12-18T17:00:00Z", 480) == datetime(
        2026, 12, 18, 17, 0, tzinfo=UTC
    )
    assert _parse_datetime("2026-12-18T17:00:00+09:00", 480) == datetime(
        2026, 12, 18, 8, 0, tzinfo=UTC
    )
