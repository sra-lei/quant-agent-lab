"""策略历史表现计算的单元测试（不触库、不联网）。"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.strategy import performance as perf  # noqa: E402


def test_stats_empty():
    st = perf._stats([])
    assert st["sample_n"] == 0
    assert st["win_rate"] is None and st["mean_ret"] is None


def test_stats_basic():
    st = perf._stats([0.10, -0.05, 0.03, 0.02])
    assert st["sample_n"] == 4
    assert st["win_rate"] == 75.0
    assert st["mean_ret"] == 2.5
    assert st["median_ret"] == 2.5


def _panel():
    dates = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08"]
    eid = "stock_sh_600000"
    o = pd.DataFrame({eid: [10.0, 11.0, 12.0, 13.0, 14.0, 15.0]}, index=dates)
    c = pd.DataFrame({eid: [10.5, 11.5, 12.5, 13.5, 14.5, 15.5]}, index=dates)
    return o, c, dates


def test_forward_uses_next_open_and_exit_close():
    """T+1 开盘买入、持有 hold 日收盘卖出：11.0 → 13.5。"""
    o, c, dates = _panel()
    rets = perf._forward([("2026-12-01", "600000")], 3, o, c, dates)
    assert len(rets) == 1
    assert abs(rets[0] - (13.5 / 11.0 - 1)) < 1e-9


def test_forward_skips_out_of_range_and_unknown_codes():
    o, c, dates = _panel()
    # 持有 5 日时会超出末尾；未知代码也该跳过
    assert perf._forward([("2026-12-07", "600000")], 5, o, c, dates) == []
    assert perf._forward([("2026-12-01", "000001")], 1, o, c, dates) == []
    assert perf._forward([("2026-01-01", "600000")], 1, o, c, dates) == []
