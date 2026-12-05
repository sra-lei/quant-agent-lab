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

import os
import sqlite3
import time
from datetime import datetime
from typing import Any

import pandas as pd

from app.core import cache

KDATA = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")
LOOKBACK_DAYS = 120
META = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")


def _limit_pct(code: str) -> float:
    """按板块返回涨停阈值（判断是否涨停用）。

    北交所 30%、创业板与科创板 20%、主板 10%，留 0.2% 余量吸收四舍五入。
    """
    code = str(code)
    if code.startswith("920") or code.startswith("8") or code.startswith("4"):
        return 29.8
    if code.startswith("30") or code.startswith("688"):
        return 19.8
    return 9.8


def _load(days: int = LOOKBACK_DAYS) -> pd.DataFrame:
    """读取最近 N 个自然日的全市场日线（约 90 天 = 400k 行，约 8 秒）。"""
    conn = sqlite3.connect(f"file:{KDATA}?mode=ro", uri=True)
    try:
        latest = conn.execute("SELECT MAX(timestamp) FROM stock_1d_kdata").fetchone()[0]
        start = (pd.Timestamp(latest) - pd.Timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        df = pd.read_sql_query(
            "SELECT code, timestamp, change_pct, close, volume, turnover FROM stock_1d_kdata "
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


def _industry_map() -> dict[str, str]:
    """申万一级行业映射（code -> main_tag）。"""
    path = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            rows = conn.execute("SELECT code, main_tag FROM stock_industry").fetchall()
            return {str(c): str(t) for c, t in rows if t}
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return {}


def _scale(v: float, lo: float, hi: float) -> float:
    """把指标线性压到 0~100，超出范围截断。"""
    if hi == lo:
        return 50.0
    return round(max(0.0, min(100.0, (v - lo) / (hi - lo) * 100)), 1)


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


def _opportunity_ext(df: pd.DataFrame) -> dict[str, Any]:
    """机会雷达：五个维度全部由行情库计算。

    维度定义（均为全市场口径，非行业）：
      * 题材热度 = 今日涨停数 / 近 20 日均值
      * 量能强度 = 今日成交额 / 近 5 日均值      （没有资金流，用成交额代理，故不叫「资金强度」）
      * 赚钱效应 = 昨日涨停股今日平均涨幅        （接力赚钱效应）
      * 持续性   = 连板股数 / 涨停数
      * 拥挤度   = 成交额前 3 行业占比           （越高越拥挤）
    """
    ind_map = _industry_map()
    d = df.copy()
    d["ind"] = d["code"].astype(str).map(ind_map)
    d = d.sort_values(["code", "d"])
    blk = (~d["is_lu"]).groupby(d["code"]).cumsum()
    d["streak"] = d.groupby([d["code"], blk])["is_lu"].cumsum()

    days = sorted(d["d"].unique())[-40:]
    rows: list[dict[str, Any]] = []
    prev_lu: list[str] | None = None
    for day in days:
        cur = d[d["d"] == day]
        lu_n = int(cur["is_lu"].sum())
        multi = int((cur["streak"] >= 2).sum())
        amt = float(cur["turnover"].sum() or 0)
        promote = float(cur.loc[cur["code"].isin(prev_lu), "change_pct"].mean()) if prev_lu else None
        by_ind = cur.dropna(subset=["ind"]).groupby("ind")["turnover"].sum().sort_values(ascending=False)
        total_amt = float(by_ind.sum()) or 1.0
        conc = float(by_ind.head(3).sum()) / total_amt
        rows.append({"d": day, "lu": lu_n, "multi": multi, "amt": amt,
                     "promote": promote, "conc": conc})
        prev_lu = cur.loc[cur["is_lu"], "code"].astype(str).tolist()

    ext = pd.DataFrame(rows).set_index("d")
    ext["lu_ratio"] = ext["lu"] / ext["lu"].rolling(20, min_periods=5).mean()
    ext["amt_ratio"] = ext["amt"] / ext["amt"].shift(1).rolling(5, min_periods=3).mean()
    ext["multi_ratio"] = ext["multi"] / ext["lu"].where(ext["lu"] > 0, 1)

    def axes_of(r: pd.Series) -> list[float]:
        return [
            _scale(float(r["lu_ratio"]) if pd.notna(r["lu_ratio"]) else 1.0, 0.4, 2.0),
            _scale(float(r["amt_ratio"]) if pd.notna(r["amt_ratio"]) else 1.0, 0.6, 1.6),
            _scale(float(r["promote"]) if pd.notna(r["promote"]) else 0.0, -4.0, 4.0),
            _scale(float(r["multi_ratio"]) if pd.notna(r["multi_ratio"]) else 0.0, 0.0, 0.35),
            _scale(float(r["conc"]), 0.35, 0.75),
        ]

    today_axes = axes_of(ext.iloc[-1])
    tail5 = ext.iloc[-6:-1] if len(ext) >= 6 else ext.iloc[:-1]
    ma5 = [round(sum(axes_of(r)[i] for _, r in tail5.iterrows()) / max(len(tail5), 1), 1)
           for i in range(5)]

    # 行业机会：今日涨幅 + 涨停数 + 5 日强度
    last_day = d["d"].max()
    cur = d[d["d"] == last_day].dropna(subset=["ind"])
    prev5 = d[d["d"].isin(sorted(d["d"].unique())[-6:-1])].dropna(subset=["ind"])
    agg = cur.groupby("ind").agg(
        n=("code", "count"), chg=("change_pct", "mean"), lu=("is_lu", "sum"),
        amt=("turnover", "sum"),
    )
    agg5 = prev5.groupby("ind")["change_pct"].mean().rename("chg5")
    agg = agg.join(agg5).fillna(0)
    # 游资视角：涨停家数最能反映资金主攻方向，其次看 5 日强度，当日涨幅只作辅助。
    # 没有涨停的行业不算「机会」。
    cand = agg[agg["lu"] >= 2].copy()
    if cand.empty:
        cand = agg[agg["lu"] >= 1].copy()
    cand["score"] = (
        cand["lu"].rank(pct=True) * 0.50
        + cand["chg5"].rank(pct=True) * 0.30
        + cand["chg"].rank(pct=True) * 0.20
    )
    top = cand.sort_values("score", ascending=False).head(3)

    picks = []
    for ind, r in top.iterrows():
        chg5_rank = int(agg["chg5"].rank(ascending=False)[ind])
        lu_rank = int(agg["lu"].rank(ascending=False)[ind])
        picks.append({
            "direction": str(ind),
            "conviction": round(float(r["score"]), 2),
            "reason": (f"涨停 {int(r['lu'])} 家（第 {lu_rank}/{len(agg)}），"
                       f"5 日强度第 {chg5_rank}/{len(agg)}，今日均涨 {r['chg']:+.2f}%"),
        })

    return {"axes": today_axes, "axes_ma5": ma5, "picks": picks,
            "industry_count": int(len(agg)), "detail": ext.iloc[-1].to_dict()}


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


def build_brief(row, idx: float, phase_label: str) -> str:
    """生成战略要览文案。row 可以是 Series 或 dict（便于用外部数据源覆盖涨停数）。"""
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

    try:
        ext = _opportunity_ext(df)
    except Exception as exc:  # noqa: BLE001
        ext = {"axes": None, "axes_ma5": None, "picks": [], "error": f"{type(exc).__name__}: {exc}"}

    return {
        "as_of_date": str(g.index[-1]),
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "series": series,
        "ma20": ma20,
        "today": {
            "n": int(last["n"]), "up": int(last["up"]), "down": int(last["down"]),
            "med": round(float(last["med"]), 2), "lu": int(last["lu"]), "ld": int(last["ld"]),
            "idx": idx_today, "prev_idx": idx_prev, "delta": delta,
            "prev_lu": int(prev["lu"]), "prev_med": round(float(prev["med"]), 2),
        },
        "phase": phase,
        "trend_5d": trend_5d,
        "brief": build_brief(last, idx_today, phase["label"]),
        "evidences": evidences,
        "extremes": extremes,
        "opportunity": ext,
    }


def _latest_trade_date() -> str:
    """库里最新的交易日，用作缓存键（走 timestamp 索引，毫秒级）。"""
    conn = sqlite3.connect(f"file:{KDATA}?mode=ro", uri=True)
    try:
        row = conn.execute("SELECT MAX(timestamp) FROM stock_1d_kdata").fetchone()
    finally:
        conn.close()
    return str(row[0])[:10] if row and row[0] else datetime.now().strftime("%Y-%m-%d")


def snapshot(force: bool = False) -> dict[str, Any]:
    """取全市场快照。

    缓存键是**交易日**：同一天内反复访问只算一次，收盘后锁定到次日开盘。
    `force=True` 绕过缓存（页面的「刷新」按钮）。
    """
    trade_date = _latest_trade_date()
    data, meta = cache.memo("market", trade_date, _compute, kind="daily", refresh=force)
    out = dict(data)
    out["_cache"] = meta
    global _last_meta
    _last_meta = meta
    return out


_last_meta: dict[str, Any] = {}


def last_cache_meta() -> dict[str, Any]:
    """最近一次 snapshot() 的缓存元信息（供接口层回显命中情况）。"""
    return dict(_last_meta)
