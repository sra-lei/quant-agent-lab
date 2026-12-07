"""持仓浮动盈亏口径：毛额 / 预估卖出费用 / 净额。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.repo.positions import enrich, est_sell_fee  # noqa: E402


def test_est_sell_fee_uses_commission_minimum():
    """小市值时佣金走 5 元最低，而不是按比例。"""
    fee = est_sell_fee(37_940)
    # 印花税 0.05% + 过户费 0.001% + 佣金 max(5, 3.79)
    assert abs(fee - (37_940 * 0.0005 + 37_940 * 0.00001 + 5.0)) < 0.01


def test_est_sell_fee_zero_for_empty():
    assert est_sell_fee(0) == 0.0


def test_enrich_reports_gross_and_net():
    """银之杰：成本 30.364、现价 27.10、1400 股。

    毛 = (27.10-30.364)*1400 = -4569.6
    净 = 毛 - 预估卖出费用
    """
    item = {"quantity": 1400, "avg_cost": 30.364}
    quote = {"price": 27.10, "prev_close": 29.51, "date": "2026-12-07"}
    out = enrich(item, quote)

    assert out["pnl_gross"] == -4569.6
    assert out["est_sell_fee"] == 24.35
    assert out["pnl"] == -4593.95
    assert out["pnl"] < out["pnl_gross"]  # 净额一定比毛额更差


def test_enrich_matches_ths_reference():
    """与同花顺参考值对齐：-4594.47，误差应在 1 元内。"""
    item = {"quantity": 1400, "avg_cost": 30.364}
    quote = {"price": 27.10, "prev_close": 29.51, "date": "2026-12-07"}
    out = enrich(item, quote)
    assert abs(out["pnl"] - (-4594.47)) < 1.0


def test_enrich_handles_missing_quote():
    out = enrich({"quantity": 100, "avg_cost": 10.0}, None)
    assert out["pnl"] is None
    assert out["est_sell_fee"] is None
