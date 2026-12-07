"""交易日判断。

优先用复要（同花顺）交易日历——它有真正的节假日安排；接口不可用时
退回「周一~周五」的粗判，并在日志里留痕，避免整条链路因为一个日历挂掉。
"""

from __future__ import annotations

import logging
from functools import lru_cache

log = logging.getLogger(__name__)


@lru_cache(maxsize=256)
def is_trading_day(day: str) -> bool:
    """`day` 为 YYYY-MM-DD。返回该日是否为 A 股交易日。"""
    try:
        from app.repo import fuyao

        if fuyao.configured():
            ymd = day.replace("-", "")
            return ymd in fuyao.trading_days(ymd, ymd)
    except Exception as exc:  # noqa: BLE001 - 日历不可用不该阻塞任务
        log.warning("交易日历不可用，退回按周几判断 day=%s err=%s", day, exc)

    from datetime import date

    return date.fromisoformat(day).weekday() < 5
