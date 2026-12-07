"""排序型策略信号生成函数的单元测试（reversal / momentum / lowvol）。

跑法：cd /home/ubuntu/quant-agent-lab && ~/.hermes/hermes-agent/venv/bin/python -m pytest backend/tests/test_generate_ranking.py -q

不读真实数据库、不联网：engine.load_prices 与 generate._names 全部 mock，
只对引擎的 _score（纯 pandas 计算）和 generate 的组装逻辑做真实断言。
"""

from __future__ import annotations

import math
import sys
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.strategy import engine  # noqa: E402
from app.strategy import generate as gen  # noqa: E402

N = 30
DAYS = 80
TREND_LOOKBACK = {"reversal": 20, "momentum": 60}


def _dates() -> list[str]:
    """80 个工作日（不含周末）。"""
    idx = pd.bdate_range("2026-08-03", periods=DAYS)
    return [d.strftime("%Y-%m-%d") for d in idx]


def _entity(i: int) -> str:
    return f"stock_sz_{i:06d}"


def _code(i: int) -> str:
    return f"{i:06d}"


@contextmanager
def _patches(close: pd.DataFrame, dates: list[str]):
    """同时 mock 掉行情读取和名称补全，保证测试不触库。"""
    with mock.patch.object(
        engine, "load_prices", return_value=(close.copy(), close.copy(), list(dates))
    ), mock.patch.object(
        gen, "_names", side_effect=lambda codes: {c: f"名称{c}" for c in codes}
    ):
        yield


def _make_trend_close() -> pd.DataFrame:
    """几何趋势盘：每只标的日漂移线性分布，20/60 日涨跌幅严格随漂移单调。"""
    r = np.linspace(-0.02, 0.02, N)
    dates = _dates()
    arr = np.empty((DAYS, N))
    for j in range(DAYS):
        arr[j] = 100.0 * (1 + r) ** j
    return pd.DataFrame(arr, index=dates, columns=[_entity(i) for i in range(N)])


def _make_vol_close() -> pd.DataFrame:
    """交替 ±a_i 收益盘：60 日波动率严格随 a_i 单调，标的 0 波动最小。"""
    amp = np.linspace(0.0005, 0.02, N)
    t = np.arange(DAYS)
    sign = np.where(t % 2 == 0, 1.0, -1.0)
    dates = _dates()
    arr = np.empty((DAYS, N))
    for i in range(N):
        rets = amp[i] * sign
        arr[:, i] = 100.0 * np.cumprod(1.0 + rets)
    return pd.DataFrame(arr, index=dates, columns=[_entity(i) for i in range(N)])


def _assert_common(out: list[dict], ev_key: str) -> None:
    assert 0 < len(out) <= 200
    ranks = [r["rank"] for r in out]
    assert ranks == list(range(1, len(out) + 1)), "rank 应从 1 连续"

    n = out[0]["evidence"]["参与排序标的数"]
    assert n == N

    pct = [r["percentile"] for r in out]
    assert pct == sorted(pct, reverse=True), "percentile 应单调递减"
    for r in out:
        assert r["percentile"] == round((n - r["rank"]) / n * 100, 2)
        ev = r["evidence"]
        for key in ("收盘价", "排名", "参与排序标的数", ev_key):
            assert key in ev, f"evidence 缺字段 {key}"
        assert ev["排名"] == r["rank"]
        assert ev["参与排序标的数"] == n
        assert isinstance(r["name"], str) and r["name"], "名称应已补全"


def test_reversal_ranks_biggest_loser_first():
    close = _make_trend_close()
    dates = list(close.index)
    with _patches(close, dates):
        out = gen.gen_reversal(dates[-1])
    _assert_common(out, "20日涨跌幅%")
    # 日漂移最小（-2%）的标的跌得最多，应排第一，且 20 日涨跌幅为负
    assert out[0]["code"] == _code(0)
    assert out[0]["evidence"]["20日涨跌幅%"] < 0
    assert out[0]["trigger"] == "20 日跌幅居前"


def test_momentum_ranks_biggest_gainer_first():
    close = _make_trend_close()
    dates = list(close.index)
    with _patches(close, dates):
        out = gen.gen_momentum(dates[-1])
    _assert_common(out, "60日涨跌幅%")
    assert out[0]["code"] == _code(N - 1)
    assert out[0]["evidence"]["60日涨跌幅%"] > 0
    assert out[0]["trigger"] == "60 日涨幅居前"


def test_lowvol_ranks_lowest_volatility_first():
    close = _make_vol_close()
    dates = list(close.index)
    with _patches(close, dates):
        out = gen.gen_lowvol(dates[-1])
    _assert_common(out, "60日年化波动率%")
    # 标的 0 波动最小，排第一；年化波动率随 rank 单调不减
    assert out[0]["code"] == _code(0)
    vols = [r["evidence"]["60日年化波动率%"] for r in out]
    assert vols == sorted(vols)
    assert out[0]["trigger"] == "60 日波动率最低"


def test_non_trading_day_returns_empty():
    close = _make_trend_close()
    dates = list(close.index)
    with _patches(close, dates):
        assert gen.gen_reversal("2026-09-05") == []  # 周六，不在交易日列表里
        assert gen.gen_momentum("2026-09-05") == []
        assert gen.gen_lowvol("2026-09-05") == []


def test_top_n_caps_at_200():
    big_n = 250
    r = np.linspace(-0.02, 0.02, big_n)
    dates = _dates()
    arr = np.empty((DAYS, big_n))
    for j in range(DAYS):
        arr[j] = 100.0 * (1 + r) ** j
    close = pd.DataFrame(arr, index=dates, columns=[_entity(i) for i in range(big_n)])
    load = mock.patch.object(
        engine, "load_prices", return_value=(close.copy(), close.copy(), list(dates))
    )
    names = mock.patch.object(gen, "_names", side_effect=lambda codes: {c: c for c in codes})
    with load, names:
        out = gen.gen_reversal(dates[-1])
    assert len(out) == 200
    ranks = [r["rank"] for r in out]
    assert ranks == list(range(1, 201))
