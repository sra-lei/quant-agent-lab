"""全市场行情统计（只读本地行情库）。

供总览大屏的「全景态势」与「情绪脉搏」两块使用。

数据来源：`~/zvt-home/data/em/em_stock_1d_kdata.db`（不复权，涨跌停判定要用真实价）。
注意查询必须用 `timestamp >= ? AND timestamp < ?` 走索引；
用 `substr(timestamp,1,10)=?` 会让索引失效，单日查询就要几分钟。

口径说明
--------
* 涨跌停用涨跌幅阈值判定：创业板(30x) 19.8%，其余 9.8%，ST 的 5% 不单独处理（略少计）
* 没有流通市值数据，所有聚合都是等权
* 情绪指数是自己定义的合成指标，公式见 `_sentiment_index`，不是外部指数
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

import pandas as pd

KDATA = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")
CACHE = Path(__file__).resolve().parents[2] / ".cache" / "market_snapshot.json"
TTL_SECONDS = 600
LOOKBACK_DAYS = 120
META = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")

_lock = threading.Lock()
_mem: dict[str, Any] = {"ts": 0.0, "data": None}


def _limit_pct(code: str) -> float:
    return 19.8 if code.startswith("30") else 9.8


def _load(days: int = LOOKBACK_DAYS) -> pd.DataFrame:
    """读取最近 N 个自然日的全市场日线（约 90 天 = 400k 行，约 8 秒）。"""
    conn = sqlite3.connect(f"file:{KDATA}?mode=ro", uri=True)
    try:
        latest = conn.execute("SELECT MAX(timestamp) FROM stock_1d_kdata").fetchone()[0]
        start = (pd.Timestamp(latest) - pd.Timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        df = pd.read_sql_query(
            "SELECT code, timestamp, change_pct, close, volume FROM stock_1d_kdata "
            "WHERE timestamp >= ? AND timestamp <= ?",
            conn, params=(start, latest),
        )
    finally:
        conn.close()
    df["d"] = df["timestamp"].astype(str).str[:10]
    df["change_pct"] = pd.to_numeric(df["change_pct"], errors="coerce")
    df = df.dropna(subset=["change_pct"])
    df["lim"] = df["code"].map(lambda c: _limit_pct(str(c)))
    df["is_lu"] = df["change_pct"] >= df["lim"]
    df["is_ld"] = df["change_pct"] <= -df["lim"]
    return df


def _names(codes: list[str]) -> dict[str, str]:
    if not codes:
        return {}
    try:
        conn = sqlite3.connect(f"file:{META}?mode=ro", uri=True)
        try:
            marks = ",".join("?" * len(codes))
            rows = conn.execute(f"SELECT code, name FROM stock WHERE code IN ({marks})", codes).fetchall()
            return {str(c): str(n) for c, n in rows}
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return {}


def _streaks(df: pd.DataFrame) -> dict[str, int]:
    """截至最新交易日，每只股票的连续涨停天数。"""
    last_day = df["d"].max()
    out: dict[str, int] = {}
    sub = df.sort_values(["code", "d"])
    for code, g in sub.groupby("code", sort=False):
        flags = g["is_lu"].tolist()
        days = g["d"].tolist()
        if not flags or days[-1] != last_day:
            continue
        n = 0
        for f in reversed(flags):
            if not f:
                break
            n += 1
        if n >= 2:
            out[str(code)] = n
    return out


def _sentiment_index(row: pd.Series) -> float:
    """合成情绪指数 0~100（自定义口径，非外部指数）。

    用 tanh 做有界压缩，避免直接截断把不同强度的日子压成同一个值
    （早期版本用 50±分量再 clamp，导致极值日全部顶在 1.0 / 99.0，看不出差异）。

    z = 0.9 × 涨跌家数占比 + 0.5 × 中位涨幅/4 + 0.4 × 涨停跌停差占比
    """
    n = max(int(row["n"]), 1)
    breadth = (row["up"] - row["down"]) / n            # -1 ~ +1
    median = max(-6.0, min(6.0, float(row["med"]))) / 4.0
    limit = max(-0.02, min(0.02, (row["lu"] - row["ld"]) / n))
    z = 0.9 * breadth + 0.5 * median + 0.4 * (limit / 0.02)
    return round(50 + 45 * math_thanh(z), 1)


def math_thanh(x: float) -> float:
    """tanh，避免额外 import。"""
    e = 2.718281828459045
    try:
        return (e ** x - e ** (-x)) / (e ** x + e ** (-x))
    except OverflowError:
        return 1.0 if x > 0 else -1.0


def _phase(series: list[dict[str, Any]]) -> dict[str, Any]:
    """按情绪指数的高低与方向粗分四个阶段。"""
    vals = [s["value"] for s in series]
    today = vals[-1]
    prev = vals[-2] if len(vals) > 1 else today

    if today >= 65:
        key, label = ("climax", "高潮") if today >= prev else ("ebb", "退潮")
    elif today <= 35:
        key, label = ("recover", "修复") if today >= prev else ("freeze", "冰点")
    else:
        key, label = ("mixed", "震荡") if today >= prev else ("ebb", "退潮")

    # 阶段已持续天数
    days = 1
    for v in reversed(vals[:-1]):
        same = (v >= 65) if label in ("高潮", "退潮") and today >= 65 else None
        if same is None:
            break
        if same != (v >= 65):
            break
        days += 1
    return {"key": key, "label": label, "since": series[-days]["date"] if days <= len(series) else series[0]["date"], "days": days}


def _brief(row: pd.Series, idx: float, phase_label: str) -> str:
    parts = [
        f"全市场上涨 {int(row['up'])} 家、下跌 {int(row['down'])} 家，中位涨跌幅 {row['med']:+.2f}%，"
        f"涨停 {int(row['lu'])} 家、跌停 {int(row['ld'])} 家。",
        f"情绪指数 {idx:.1f}，处于「{phase_label}」阶段。",
    ]
    if row["up"] / max(int(row["n"]), 1) >= 0.6:
        parts.append("普涨格局，赚钱效应扩散。")
    elif row["up"] / max(int(row["n"]), 1) <= 0.2:
        parts.append("普跌格局，亏钱效应明显，注意控制仓位。")
    else:
        parts.append("结构性行情，涨跌分化。")
    return "".join(parts)


def _compute() -> dict[str, Any]:
    df = _load()
    g = df.groupby("d").agg(
        n=("code", "count"),
        up=("change_pct", lambda s: int((s > 0).sum())),
        down=("change_pct", lambda s: int((s < 0).sum())),
        med=("change_pct", "median"),
        lu=("is_lu", "sum"),
        ld=("is_ld", "sum"),
        amount=("volume", "sum"),
    ).sort_index()
    g["lu"] = g["lu"].astype(int)
    g["ld"] = g["ld"].astype(int)
    g["idx"] = g.apply(_sentiment_index, axis=1)

    series = [{"date": str(d), "value": float(v)} for d, v in g["idx"].tail(60).items()]
    last = g.iloc[-1]
    prev = g.iloc[-2] if len(g) > 1 else last
    ma20 = round(float(g["idx"].tail(20).mean()), 1)

    streaks = _streaks(df)
    last_day = df["d"].max()
    today = df[df["d"] == last_day]
    hot = sorted(streaks.items(), key=lambda kv: -kv[1])[:2]
    cold = today.nsmallest(2, "change_pct")

    extremes: list[dict[str, Any]] = []
    name_map = _names([c for c, _ in hot] + [str(r["code"]) for _, r in cold.iterrows()])
    for code, n in hot:
        extremes.append({"type": "stock", "code": code, "name": name_map.get(code, code),
                         "reason": f"{n} 连板，情绪最高标", "side": "hot"})
    for _, r in cold.iterrows():
        c = str(r["code"])
        extremes.append({"type": "stock", "code": c, "name": name_map.get(c, c),
                         "reason": f"跌 {r['change_pct']:.2f}%，当日最弱", "side": "cold"})

    phase = _phase(series)
    idx_today = float(g["idx"].iloc[-1])
    idx_prev = float(prev["idx"])
    delta = round(idx_today - idx_prev, 1)
    trend_5d = "up" if idx_today >= float(g["idx"].iloc[-6]) else "down"

    evidences = [
        {"label": "涨跌家数", "value": f"{int(last['up'])} / {int(last['down'])}",
         "change": f"中位 {last['med']:+.2f}%"},
        {"label": "涨停/跌停", "value": f"{int(last['lu'])} / {int(last['ld'])}",
         "change": f"连板最高 {hot[0][1] if hot else 0} 板"},
        {"label": "情绪指数", "value": f"{idx_today:.1f}", "change": f"{delta:+.1f}"},
    ]

    return {
        "as_of_date": str(g.index[-1]),
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "series": series,
        "ma20": ma20,
        "today": {
            "n": int(last["n"]), "up": int(last["up"]), "down": int(last["down"]),
            "med": round(float(last["med"]), 2), "lu": int(last["lu"]), "ld": int(last["ld"]),
            "idx": idx_today, "prev_idx": idx_prev, "delta": delta,
        },
        "phase": phase,
        "trend_5d": trend_5d,
        "brief": _brief(last, idx_today, phase["label"]),
        "evidences": evidences,
        "extremes": extremes,
    }


def snapshot(force: bool = False) -> dict[str, Any]:
    """取全市场快照，内存 → 磁盘 → 重算三级缓存。"""
    now = time.time()
    if not force and _mem["data"] and now - _mem["ts"] < TTL_SECONDS:
        return _mem["data"]

    with _lock:
        if not force and _mem["data"] and time.time() - _mem["ts"] < TTL_SECONDS:
            return _mem["data"]

        if not force and CACHE.is_file():
            try:
                cached = json.loads(CACHE.read_text())
                age = time.time() - float(cached.get("_ts", 0))
                if age < TTL_SECONDS:
                    _mem["data"], _mem["ts"] = cached, now
                    return cached
            except Exception:  # noqa: BLE001
                pass

        data = _compute()
        data["_ts"] = time.time()
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(data, ensure_ascii=False))
        _mem["data"], _mem["ts"] = data, now
        return data
