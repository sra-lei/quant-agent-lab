"""生成当日策略信号并落库。

用法（在 backend 目录）：

    python3 -m app.strategy.generate --strategy ermai --date 2026-12-07
    python3 -m app.strategy.generate --strategy zhongshu --date 2026-12-07
    python3 -m app.strategy.generate --strategy all --date 2026-12-07

设计要点：
- 每个策略只负责「某交易日筛出哪些标的 + 证据」，落库与聚合在 repo 层
- 同一天重跑幂等（按 strategy + trade_date 整批替换）
- 没有信号时返回 0 条并通过 status=ok 表达，与失败严格区分
- 中枢突破在中枢因子库上计算，价格是**后复权**口径，证据里同时给出实际收盘，避免误读
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
from datetime import date, timedelta
from typing import Any

SIGNALS_DB = os.path.expanduser("~/zvt-home/trade_signals.db")
META_DB = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
RAW_DB = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")
ZEN_DB = os.path.expanduser("~/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db")


def _q(db_path: str, sql: str, params: tuple | list) -> list[tuple]:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _names(codes: list[str]) -> dict[str, str]:
    """code → 名称。meta 库按 code 查，不靠 entity_id 拼。"""
    if not codes:
        return {}
    marks = ",".join("?" * len(codes))
    rows = _q(META_DB, f"SELECT code, name FROM stock WHERE code IN ({marks})", list(codes))
    return {c: n for c, n in rows}


def _raw_close(codes: list[str], trade_date: str) -> dict[str, float]:
    """不复权收盘价，用于对照展示真实价格。"""
    if not codes:
        return {}
    marks = ",".join("?" * len(codes))
    eids = [f"stock_{'sh' if c.startswith(('6', '5')) else 'sz'}_{c}" for c in codes]
    emarks = ",".join("?" * len(eids))
    rows = _q(
        RAW_DB,
        f"SELECT entity_id, close FROM stock_1d_kdata "
        f"WHERE substr(timestamp,1,10)=? AND entity_id IN ({emarks})",
        [trade_date, *eids],
    )
    out: dict[str, float] = {}
    for eid, close in rows:
        out[eid.split("_")[-1]] = round(float(close), 3)
    return out


# --------------------------------------------------------------------- 二买
def gen_ermai(trade_date: str) -> list[dict[str, Any]]:
    rows = _q(
        SIGNALS_DB,
        "SELECT stock_code, stock_name, current_price, strength, pct_3d, amplitude, "
        "main_tag, signal_type, ma5, ma20 FROM daily_signals WHERE trade_date = ?",
        (trade_date,),
    )
    out = []
    miss = [r[0] for r in rows if not r[1]]
    fallback = _names(miss)
    for code, name, price, strength, pct3, amp, tag, stype, ma5, ma20 in rows:
        out.append({
            "code": code,
            "name": name or fallback.get(code, ""),
            "score": round(strength, 4) if strength is not None else None,
            "trigger": stype or "底分型确认",
            "evidence": {
                "现价": price,
                "分型力度": round(strength, 4) if strength is not None else None,
                "3日涨幅%": pct3,
                "振幅": amp,
                "MA5": ma5,
                "MA20": ma20,
                "主标签": tag,
            },
        })
    return out


# ----------------------------------------------------------------- 中枢突破
def gen_zhongshu(trade_date: str, max_break_pct: float = 0.05,
                 confirm_days: int = 3, lookback: int = 5,
                 min_box_days: int = 10) -> list[dict[str, Any]]:
    """截至 trade_date 的窗口内，找出当日首次突破中枢上沿的标的。

    窗口 120 个自然日，覆盖 10 日成型 + 5 日确认 + 指标预热。
    """
    from app.strategy import zhongshu as zs

    start = (date.fromisoformat(trade_date) - timedelta(days=120)).isoformat()
    panel = zs.load_panel(start, trade_date)
    if panel.empty:
        return []
    sig = zs.build_signals(panel, max_break_pct=max_break_pct,
                           confirm_days=confirm_days, lookback=lookback,
                           min_box_days=min_box_days)
    today = sig[sig["d"] == trade_date]
    if today.empty:
        return []

    panel = panel.sort_values(["entity_id", "d"])
    box_key = panel["y0"].astype(str) + "_" + panel["y1"].astype(str)
    panel["box_run"] = box_key.groupby(panel["entity_id"], sort=False).transform(
        lambda s: s.groupby((s != s.shift()).cumsum()).cumcount() + 1
    )
    today_full = panel[(panel["d"] == trade_date) & (panel["entity_id"].isin(today["entity_id"]))]

    codes = [e.split("_")[-1] for e in today_full["entity_id"]]
    names = _names(codes)
    raw = _raw_close(codes, trade_date)

    out = []
    for _, r in today_full.iterrows():
        code = r["entity_id"].split("_")[-1]
        y1, close = float(r["y1"]), float(r["close"])
        break_pct = close / y1 - 1
        out.append({
            "code": code,
            "name": names.get(code, ""),
            "score": round(break_pct, 6),   # 突破幅度，越小越「刚突破」
            "trigger": "首次突破中枢上沿",
            "evidence": {
                "实际收盘": raw.get(code),
                "收盘(后复权)": round(close, 3),
                "中枢上沿(后复权)": round(y1, 3),
                "中枢下沿(后复权)": round(float(r["y0"]), 3),
                "突破幅度%": round(break_pct * 100, 2),
                "中枢成型天数": int(r["box_run"]),
            },
        })
    return out


# ------------------------------------------------------------- 排序型（排名类）
TOP_N = 200


def _round4(v: Any) -> float | None:
    """round 到 4 位小数；None / NaN 保留 None。"""
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return round(f, 4)


def _gen_ranking(kind: str, trade_date: str, lookback: int) -> list[dict[str, Any]]:
    """排名型策略公共实现：取 trade_date 分数，降序取前 TOP_N。"""
    from app.strategy import engine

    start = (date.fromisoformat(trade_date) - timedelta(days=220)).isoformat()
    _, close, dates = engine.load_prices(start, trade_date)
    if not dates or trade_date not in dates or close.empty:
        return []

    score = engine._score(kind, close, lookback)
    if trade_date not in score.index:
        return []
    row = score.loc[trade_date].dropna()
    if row.empty:
        return []
    n = len(row)
    top = row.nlargest(TOP_N)

    if kind == "lowvol":
        value = close.pct_change().rolling(lookback).std() * math.sqrt(252) * 100
        ev_key = f"{lookback}日年化波动率%"
    else:
        value = (close / close.shift(lookback) - 1) * 100
        ev_key = f"{lookback}日涨跌幅%"

    trigger = {
        "reversal": f"{lookback} 日跌幅居前",
        "momentum": f"{lookback} 日涨幅居前",
        "lowvol": f"{lookback} 日波动率最低",
    }[kind]

    names = _names([c.split("_")[-1] for c in top.index])

    out: list[dict[str, Any]] = []
    for rank, (eid, s) in enumerate(top.items(), start=1):
        code = eid.split("_")[-1]
        out.append({
            "code": code,
            "name": names.get(code, ""),
            "score": _round4(s),
            "rank": rank,
            "percentile": round((n - rank) / n * 100, 2),
            "trigger": trigger,
            "evidence": {
                "收盘价": _round4(close.at[trade_date, eid]),
                "排名": rank,
                "参与排序标的数": n,
                ev_key: _round4(value.at[trade_date, eid]),
            },
        })
    return out


def gen_reversal(trade_date: str) -> list[dict[str, Any]]:
    return _gen_ranking("reversal", trade_date, 20)


def gen_momentum(trade_date: str) -> list[dict[str, Any]]:
    return _gen_ranking("momentum", trade_date, 60)


def gen_lowvol(trade_date: str) -> list[dict[str, Any]]:
    return _gen_ranking("lowvol", trade_date, 60)


GENERATORS = {
    "ermai": gen_ermai,
    "zhongshu": gen_zhongshu,
    "reversal": gen_reversal,
    "momentum": gen_momentum,
    "lowvol": gen_lowvol,
}


def generate(strategy: str, trade_date: str) -> dict[str, Any]:
    if strategy not in GENERATORS:
        return {"strategy": strategy, "status": "unsupported", "count": 0,
                "error": f"未实现的策略: {strategy}"}
    try:
        rows = GENERATORS[strategy](trade_date)
    except Exception as exc:  # noqa: BLE001 — 失败要暴露，不能静默成「无信号」
        return {"strategy": strategy, "status": "failed", "count": 0,
                "error": f"{type(exc).__name__}: {exc}"}

    from app.repo import strategy_signals as repo
    n = repo.replace_day(strategy, trade_date, rows, as_of=trade_date)
    return {"strategy": strategy, "status": "ok", "count": n}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", required=True, help="ermai / zhongshu / all")
    ap.add_argument("--date", required=True, help="交易日 YYYY-MM-DD")
    args = ap.parse_args()

    from app.db.session import init_db
    init_db()  # 幂等；CLI 单独运行时也要保证表存在

    targets = list(GENERATORS) if args.strategy == "all" else [args.strategy]
    results = [generate(s, args.date) for s in targets]
    print(json.dumps({"trade_date": args.date, "results": results}, ensure_ascii=False))


if __name__ == "__main__":
    main()
