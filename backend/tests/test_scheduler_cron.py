"""定时任务 cron 换算的回归测试。

背景：APScheduler 的 day_of_week 是「周一=0」，标准 cron 是「周日=0」。
直接 from_crontab 会让 `* * 1-5` 变成「周二~周六」，表现为周六照跑、周一不跑。
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.scheduler import cron_trigger  # noqa: E402

TZ = ZoneInfo("Asia/Shanghai")


def _next(expr: str, start: str) -> datetime:
    return cron_trigger(expr).get_next_fire_time(None, datetime.fromisoformat(start).replace(tzinfo=TZ))


def test_weekday_range_keeps_monday():
    """1-5 必须是周一~周五：周一起点应命中当天 16:00，而不是跳到周二。"""
    nxt = _next("0 16 * * 1-5", "2026-12-07T00:00:00")  # 2026-12-07 是周一
    assert nxt.strftime("%Y-%m-%d %H:%M") == "2026-12-07 16:00"
    assert nxt.strftime("%a") == "Mon"


def test_weekday_range_skips_weekend():
    """周五收盘后，下一次必须跳到下周一，不能落到周六。"""
    nxt = _next("0 16 * * 1-5", "2026-12-04T17:00:00")  # 周五 17:00
    assert nxt.strftime("%Y-%m-%d %H:%M") == "2026-12-07 16:00"
    assert nxt.strftime("%a") == "Mon"


def test_sunday_zero_maps_to_sunday():
    """标准 cron 的 0 = 周日，换算后仍应命中周日。"""
    nxt = _next("0 16 * * 0", "2026-12-07T00:00:00")
    assert nxt.strftime("%a") == "Sun"


def test_saturday_six_maps_to_saturday():
    nxt = _next("0 16 * * 6", "2026-12-07T00:00:00")
    assert nxt.strftime("%a") == "Sat"


def test_wildcard_still_works():
    nxt = _next("0 16 * * *", "2026-12-07T00:00:00")
    assert nxt.strftime("%Y-%m-%d 16:00") == "2026-12-07 16:00"


def test_invalid_expression_raises():
    with pytest.raises(ValueError):
        cron_trigger("0 16 * *")
