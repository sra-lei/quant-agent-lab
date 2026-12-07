"""行情工具的数据守卫（复刻智能体依赖它，防止坏数据进模型）。"""

from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents import tool_handlers as th  # noqa: E402

INDEX_DB = os.path.expanduser("~/zvt-home/data/em/em_index_1d_kdata.db")


class _Bar:
    def __init__(self, d: str, close: float) -> None:
        self.date = date.fromisoformat(d)
        self.open = close
        self.high = close
        self.low = close
        self.close = close
        self.volume = 1000.0


class _Provider:
    name = "fake"

    def __init__(self, bars):
        self._bars = bars

    def quotes(self, codes, start, end):
        return {codes[0]: self._bars}


def test_series_has_jump_detects_impossible_move():
    rows = [{"date": "2026-12-01", "close": 100.0}, {"date": "2026-12-02", "close": 130.0}]
    assert th._series_has_jump(rows) is not None


def test_series_has_jump_passes_normal_series():
    rows = [{"date": "2026-12-01", "close": 100.0}, {"date": "2026-12-02", "close": 102.0}]
    assert th._series_has_jump(rows) is None


def test_market_quotes_rejects_broken_provider_series():
    """provider 返回单日 +30% 的坏序列时，必须报错而不是把数字交给模型。"""
    # 用一个本地库里不存在的代码，逼它走 provider 分支
    ctx = th.ToolContext(provider=_Provider([_Bar("2026-12-01", 100.0), _Bar("2026-12-02", 130.0)]),
                         as_of=date(2026, 12, 7))
    out = th._market_quotes(ctx, {"code": "999999", "days": 10})
    assert "error" in out
    assert "异常跳变" in out["error"]


@pytest.mark.skipif(not os.path.exists(INDEX_DB), reason="本地指数库不存在")
def test_market_quotes_routes_index_to_local_db():
    """指数代码走本地库，不再问 provider（provider 对这些代码返回垃圾）。"""
    ctx = th.ToolContext(provider=_Provider([]), as_of=date(2026, 12, 7))
    out = th._market_quotes(ctx, {"code": "000300", "days": 20})
    assert out.get("source") == "local_index"
    assert out["count"] > 0
    assert out["last_close"] > 1000  # 沪深300 是千点级
    assert out.get("name") == "沪深300"


RAW_DB = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")


@pytest.mark.skipif(not os.path.exists(RAW_DB), reason="本地不复权日线库不存在")
def test_market_quotes_prefers_local_kline_for_stock():
    """A 股个股走本地不复权日线：全字段、真实价（不是后复权的十倍价）。"""
    ctx = th.ToolContext(provider=_Provider([]), as_of=date(2026, 12, 7))
    out = th._market_quotes(ctx, {"code": "600519", "days": 60})
    assert out.get("source") == "local_kline"
    assert out["count"] >= 20
    assert out.get("price_basis") == "不复权"
    last = out["recent"][-1]
    for field in ("open", "high", "low", "close"):
        assert last.get(field) is not None
    # 后复权价在 1 万以上，真实价应在千元级
    assert out["last_close"] < 5000
