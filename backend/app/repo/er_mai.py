"""日线二买信号：只读接入 zvt-home 数据。

设计原则
--------
1. **源库只读**：全部用 ``mode=ro`` 打开，绝不写入。源信号由
   ``~/zvt-home/daily_er_mai.py`` 生产，本模块只是读取方。
2. **不复制**：不做同步表，避免"双写不一致"和"同步静默失败"。
3. **缺列容错**：源库 schema 会随策略演进增列（如 signal_date /
   vol_shrink / vol_expand），用 PRAGMA 探测，缺列返回 None 而不是报错。
4. **缺库容错**：数据库不存在时返回空结构 + note，不抛 500。

数据位置（可用环境变量 ``ZVT_HOME`` 覆盖根目录）
------------------------------------------------
* ``trade_signals.db``                    信号表 daily_signals
* ``data/em/em_stock_meta.db``            股票名称 stock(code, name)
* ``data/em/em_stock_1d_hfq_kdata.db``    日线 stock_1d_hfq_kdata
* ``data/zvt/zvt_stock_1d_zen_factor.db`` 分型因子 stock_1d_zen_factor
"""

from __future__ import annotations

import json
import os
import sqlite3
import statistics
from pathlib import Path
from typing import Any

ZVT_HOME = Path(os.environ.get("ZVT_HOME", "~/zvt-home")).expanduser()

SIGNAL_DB = ZVT_HOME / "trade_signals.db"
META_DB = ZVT_HOME / "data" / "em" / "em_stock_meta.db"
KDATA_DB = ZVT_HOME / "data" / "em" / "em_stock_1d_hfq_kdata.db"
#: 不复权（真实成交价）——现价、止损、买入价一律用这张，不能用 hfq
RAW_DB = ZVT_HOME / "data" / "em" / "em_stock_1d_kdata.db"
ZEN_DB = ZVT_HOME / "data" / "zvt" / "zvt_stock_1d_zen_factor.db"
#: 策略每天写出的运行快照（JSON，一天一个文件）
SNAPSHOT_DIR = ZVT_HOME / "logs" / "daily"

#: 策略写入的信号类型标签。历史上出现过 '底分型'，一并接受。
SIGNAL_TYPES = ("日线二买", "底分型")

#: 止损 = 分型低点 × (1 - 该比例)
STOP_LOSS_PCT = 0.02
#: 取分型低点时回看的 K 线根数
FRACTAL_LOW_BARS = 5

#: 力度分档（与飞书文档口径一致）
TIER_HOT = 0.10
TIER_WARM = 0.05


class SourceUnavailable(RuntimeError):
    """源数据库缺失或不可读。"""


# ------------------------------------------------------------------ 连接工具
def _connect(path: Path) -> sqlite3.Connection:
    if not path.exists():
        raise SourceUnavailable(f"数据源不存在: {path}")
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    try:
        return {r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    except sqlite3.Error:
        return set()


def _entity_id(code: str) -> str:
    return f"stock_{'sh' if code.startswith('6') else 'sz'}_{code}"


def _f(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def tier_of(strength: float | None) -> str:
    if strength is None:
        return "normal"
    if strength >= TIER_HOT:
        return "hot"
    if strength >= TIER_WARM:
        return "warm"
    return "normal"


# ------------------------------------------------------------------ 名称
def _name_map(codes: list[str]) -> dict[str, str]:
    if not codes:
        return {}
    try:
        conn = _connect(META_DB)
    except SourceUnavailable:
        return {}
    try:
        marks = ",".join("?" * len(codes))
        rows = conn.execute(
            f"SELECT code, name FROM stock WHERE code IN ({marks})", codes
        ).fetchall()
        return {r["code"]: (r["name"] or "") for r in rows}
    except sqlite3.Error:
        return {}
    finally:
        conn.close()


def name_map(codes: list[str]) -> dict[str, str]:
    """公开版股票名称查询：给非二买来源的信号补名称用。"""
    return _name_map(codes)


# ------------------------------------------------------------------ 交易日
def trading_days(from_date: str | None = None, limit: int = 60) -> list[str]:
    """按升序返回最近若干交易日。"""
    conn = _connect(KDATA_DB)
    try:
        if from_date:
            rows = conn.execute(
                "SELECT DISTINCT substr(timestamp,1,10) d FROM stock_1d_hfq_kdata "
                "WHERE timestamp >= ? ORDER BY d LIMIT ?",
                (from_date, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT DISTINCT substr(timestamp,1,10) d FROM stock_1d_hfq_kdata "
                "ORDER BY d DESC LIMIT ?",
                (limit,),
            ).fetchall()
        days = [r["d"] for r in rows]
        return days if from_date else list(reversed(days))
    finally:
        conn.close()


# ------------------------------------------------------------------ 交易日列表
def read_snapshot(trade_date: str) -> dict[str, Any] | None:
    """读取策略当天写出的运行快照（池 A→E、运行状态、文档链接）。

    快照是 `daily_er_mai.py` 写的 JSON 文件，不跨库写入——策略脚本不该去碰
    应用进程的 sqlite。缺失或损坏一律返回 None，由调用方决定是否退回旧表。
    """
    path = SNAPSHOT_DIR / ("%s.json" % trade_date)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def read_snapshots(limit: int = 30) -> list[dict[str, Any]]:
    """最近的运行快照，按日期倒序（用于健康页看池子衰减）。"""
    if not SNAPSHOT_DIR.is_dir():
        return []
    files = sorted(SNAPSHOT_DIR.glob("*.json"), reverse=True)[:limit]
    out = []
    for p in files:
        snap = read_snapshot(p.stem)
        if snap:
            out.append(snap)
    return out


def list_dates(limit: int = 30) -> list[dict[str, Any]]:
    """有信号的交易日 + 当日条数。"""
    conn = _connect(SIGNAL_DB)
    try:
        marks = ",".join("?" * len(SIGNAL_TYPES))
        rows = conn.execute(
            f"""SELECT trade_date, COUNT(*) AS cnt, MAX(strength) AS top_strength
                FROM daily_signals
                WHERE signal_type IN ({marks})
                GROUP BY trade_date ORDER BY trade_date DESC LIMIT ?""",
            (*SIGNAL_TYPES, limit),
        ).fetchall()
        return [
            {
                "trade_date": r["trade_date"],
                "count": r["cnt"],
                "top_strength": _f(r["top_strength"]),
            }
            for r in rows
        ]
    finally:
        conn.close()


# ------------------------------------------------------------------ 信号列表
def list_signals(
    trade_date: str,
    tag: str | None = None,
    min_strength: float | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    conn = _connect(SIGNAL_DB)
    try:
        cols = _columns(conn, "daily_signals")
        extra = []
        for col in ("signal_date", "vol_shrink", "vol_expand"):
            extra.append(col if col in cols else f"NULL AS {col}")
        marks = ",".join("?" * len(SIGNAL_TYPES))
        sql = f"""
            SELECT stock_code, current_price, strength, pct_3d, amplitude,
                   ma5, ma20, main_tag, signal_source, {', '.join(extra)}
            FROM daily_signals
            WHERE trade_date = ? AND signal_type IN ({marks})
        """
        params: list[Any] = [trade_date, *SIGNAL_TYPES]
        if tag:
            sql += " AND main_tag = ?"
            params.append(tag)
        if min_strength is not None:
            sql += " AND strength >= ?"
            params.append(min_strength)
        sql += " ORDER BY strength DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    codes = [r["stock_code"] for r in rows]
    names = _name_map(codes)
    out = []
    for r in rows:
        strength = _f(r["strength"])
        out.append(
            {
                "trade_date": trade_date,
                "code": r["stock_code"],
                "name": names.get(r["stock_code"], ""),
                "close": _f(r["current_price"]),
                "strength": strength,
                "tier": tier_of(strength),
                "pct_3d": _f(r["pct_3d"]),
                "amplitude": _f(r["amplitude"]),
                "ma5": _f(r["ma5"]),
                "ma20": _f(r["ma20"]),
                "main_tag": r["main_tag"] or "",
                "signal_source": r["signal_source"] or "",
                "signal_date": r["signal_date"],
                "vol_shrink": _f(r["vol_shrink"]),
                "vol_expand": _f(r["vol_expand"]),
            }
        )
    return out


def recent_signals(days: int = 10, limit: int = 300) -> list[dict[str, Any]]:
    """最近 N 个交易日的策略信号，按日期倒序 + 力度倒序。

    逐日调用 ``list_signals``（表小、单日 ≤200 行），避免复制一套字段映射逻辑。
    """
    merged: list[dict[str, Any]] = []
    for day in reversed(trading_days(limit=days)):  # trading_days 返回升序，这里倒着取
        merged.extend(list_signals(trade_date=day))
    merged.sort(key=lambda r: (r["trade_date"], r.get("strength") or 0), reverse=True)
    return merged[:limit]


# ------------------------------------------------------------------ 分型低点
def fractal_low(code: str, signal_date: str) -> float | None:
    """信号日及之前 FRACTAL_LOW_BARS 根 K 线的最低价。

    用于自动生成止损位：``stop_loss = fractal_low * (1 - STOP_LOSS_PCT)``。
    数据缺失返回 None（前端留空由用户手填），不返回 0 冒充。
    """
    # 止损必须是真实可挂单的价格，所以读不复权库（raw），不是 hfq
    conn = _connect(RAW_DB)
    try:
        rows = conn.execute(
            """SELECT low FROM stock_1d_kdata
               WHERE entity_id = ? AND timestamp <= ?
               ORDER BY timestamp DESC LIMIT ?""",
            (_entity_id(code), f"{signal_date} 23:59:59", FRACTAL_LOW_BARS),
        ).fetchall()
    finally:
        conn.close()
    lows = [v for v in (_f(r["low"]) for r in rows) if v]
    return min(lows) if lows else None


def suggested_stop(code: str, signal_date: str) -> dict[str, Any]:
    low = fractal_low(code, signal_date)
    if low is None:
        return {"fractal_low": None, "stop_loss": None, "source": "unavailable"}
    return {
        "fractal_low": round(low, 2),
        "stop_loss": round(low * (1 - STOP_LOSS_PCT), 2),
        "source": f"分型低点×{1 - STOP_LOSS_PCT:.2f}",
    }


# ------------------------------------------------------------------ 单只详情
def stock_detail(code: str, trade_date: str, bars: int = 60) -> dict[str, Any]:
    conn = _connect(KDATA_DB)
    try:
        rows = conn.execute(
            """SELECT substr(timestamp,1,10) d, open, high, low, close, volume
               FROM stock_1d_hfq_kdata
               WHERE entity_id = ? AND substr(timestamp,1,10) <= ?
               ORDER BY timestamp DESC LIMIT ?""",
            (_entity_id(code), trade_date, bars),
        ).fetchall()
    finally:
        conn.close()
    kline = [
        {
            "date": r["d"],
            "open": _f(r["open"]),
            "high": _f(r["high"]),
            "low": _f(r["low"]),
            "close": _f(r["close"]),
            "volume": _f(r["volume"]),
        }
        for r in reversed(rows)
    ]

    # 该股票历史上所有二买信号
    conn = _connect(SIGNAL_DB)
    try:
        marks = ",".join("?" * len(SIGNAL_TYPES))
        hist = conn.execute(
            f"""SELECT trade_date, strength FROM daily_signals
                WHERE stock_code = ? AND signal_type IN ({marks})
                ORDER BY trade_date DESC LIMIT 50""",
            (code, *SIGNAL_TYPES),
        ).fetchall()
    finally:
        conn.close()

    name = _name_map([code]).get(code, "")
    return {
        "code": code,
        "name": name,
        "kline": kline,
        "history": [
            {"trade_date": r["trade_date"], "strength": _f(r["strength"])} for r in hist
        ],
    }


# ------------------------------------------------------------------ 复盘
def _closes_on(date_str: str) -> dict[str, float]:
    conn = _connect(KDATA_DB)
    try:
        rows = conn.execute(
            "SELECT entity_id, close FROM stock_1d_hfq_kdata WHERE timestamp BETWEEN ? AND ?",
            (f"{date_str} 00:00:00", f"{date_str} 23:59:59"),
        ).fetchall()
    finally:
        conn.close()
    return {r["entity_id"]: _f(r["close"]) or 0.0 for r in rows}


def review(
    from_date: str | None = None,
    to_date: str | None = None,
    horizon: int = 5,
) -> dict[str, Any]:
    """历史信号后验表现。

    口径（用户确认）：
    * **胜率 = 信号日之后 horizon 个交易日收盘收益 > 0**（绝对收益，非超额）
    * 同时给出相对全市场中位的超额收益，用于判断是否跑赢市场
    * 聚合一律**按交易日等权**，避免某天的批量信号把结论带偏
    """
    conn = _connect(SIGNAL_DB)
    try:
        marks = ",".join("?" * len(SIGNAL_TYPES))
        sql = f"""SELECT trade_date, stock_code, strength, main_tag
                  FROM daily_signals WHERE signal_type IN ({marks})"""
        params: list[Any] = [*SIGNAL_TYPES]
        if from_date:
            sql += " AND trade_date >= ?"
            params.append(from_date)
        if to_date:
            sql += " AND trade_date <= ?"
            params.append(to_date)
        sql += " ORDER BY trade_date"
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    if not rows:
        return {"samples": 0, "days": 0, "win_rate": None, "avg_return": None,
                "avg_excess": None, "by_date": [], "by_tier": [], "by_tag": [],
                "horizon": horizon, "note": "区间内没有信号"}

    # 建立 交易日 -> 第 horizon 个交易日
    days_asc = trading_days(limit=4000)
    dindex = {d: i for i, d in enumerate(days_asc)}

    by_date: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_date.setdefault(r["trade_date"], []).append(
            {"code": r["stock_code"], "strength": _f(r["strength"]), "tag": r["main_tag"] or ""}
        )

    close_cache: dict[str, dict[str, float]] = {}

    def closes(d: str) -> dict[str, float]:
        if d not in close_cache:
            close_cache[d] = _closes_on(d)
        return close_cache[d]

    date_stats: list[dict[str, Any]] = []
    detail_rows: list[dict[str, Any]] = []
    for d, items in sorted(by_date.items()):
        i = dindex.get(d)
        if i is None or i + horizon >= len(days_asc):
            continue
        d_end = days_asc[i + horizon]
        c0, c1 = closes(d), closes(d_end)
        shared = [k for k in c0 if k in c1 and c0[k] > 0]
        if not shared:
            continue
        market_rets = [c1[k] / c0[k] - 1 for k in shared]
        market_med = statistics.median(market_rets)

        rets, excess = [], []
        for it in items:
            eid = _entity_id(it["code"])
            if eid not in c0 or eid not in c1 or c0[eid] <= 0:
                continue
            r = c1[eid] / c0[eid] - 1
            rets.append(r)
            excess.append(r - market_med)
            detail_rows.append(
                {
                    "trade_date": d,
                    "code": it["code"],
                    "strength": it["strength"],
                    "tier": tier_of(it["strength"]),
                    "tag": it["tag"],
                    "return": round(r, 4),
                    "excess": round(r - market_med, 4),
                }
            )
        if not rets:
            continue
        date_stats.append(
            {
                "trade_date": d,
                "count": len(rets),
                "win_rate": round(sum(1 for x in rets if x > 0) / len(rets) * 100, 1),
                "avg_return": round(statistics.mean(rets) * 100, 2),
                "avg_excess": round(statistics.mean(excess) * 100, 2),
                "market_median": round(market_med * 100, 2),
                "end_date": d_end,
            }
        )

    def _group(rows_: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
        buckets: dict[str, list[dict[str, Any]]] = {}
        for r in rows_:
            buckets.setdefault(r[key], []).append(r)
        out = []
        for k, vals in buckets.items():
            rets = [v["return"] for v in vals]
            ex = [v["excess"] for v in vals]
            out.append(
                {
                    key: k,
                    "samples": len(vals),
                    "win_rate": round(sum(1 for x in rets if x > 0) / len(rets) * 100, 1),
                    "avg_return": round(statistics.mean(rets) * 100, 2),
                    "avg_excess": round(statistics.mean(ex) * 100, 2),
                }
            )
        order = {"hot": 0, "warm": 1, "normal": 2}
        out.sort(key=lambda x: order.get(str(x[key]), 9) if key == "tier" else -x["samples"])
        return out

    all_rets = [r["return"] for r in detail_rows]
    all_ex = [r["excess"] for r in detail_rows]
    day_ex = [d["avg_excess"] for d in date_stats]
    day_win = [d["win_rate"] for d in date_stats]

    return {
        "horizon": horizon,
        "samples": len(detail_rows),
        "days": len(date_stats),
        # 主口径：按交易日等权（先算每日均值/胜率，再对日均值取均值），
        # 避免某一天的批量信号把结论带偏
        "win_rate": round(statistics.mean(day_win), 1) if day_win else None,
        "avg_return": round(statistics.mean([d["avg_return"] for d in date_stats]), 2) if date_stats else None,
        "avg_excess": round(statistics.mean(day_ex), 2) if day_ex else None,
        # 对照：按信号条数加权（同日信号多的日子权重更大）
        "win_rate_sample": round(sum(1 for x in all_rets if x > 0) / len(all_rets) * 100, 1) if all_rets else None,
        "avg_return_sample": round(statistics.mean(all_rets) * 100, 2) if all_rets else None,
        "by_date": date_stats,
        "by_tier": _group(detail_rows, "tier"),
        "by_tag": _group(detail_rows, "tag")[:12],
        "details": sorted(detail_rows, key=lambda x: (x["trade_date"], -abs(x["excess"])))[:500],
        "note": "胜率=后%d个交易日绝对收益>0；超额=相对当日全市场中位；主口径按交易日等权，*_sample 为按条数加权" % horizon,
    }


# ------------------------------------------------------------------ 健康
_HEALTH_CACHE: dict[str, Any] = {"at": 0.0, "data": None}
_HEALTH_TTL_SECONDS = 120.0


def health() -> dict[str, Any]:
    """数据健康：最新交易日、因子覆盖、异常状态。

    因子库 200 万行，GROUP BY 全表约 7 秒，因此结果缓存 2 分钟。
    """
    import time

    now = time.time()
    cached = _HEALTH_CACHE.get("data")
    if cached is not None and now - float(_HEALTH_CACHE.get("at") or 0) < _HEALTH_TTL_SECONDS:
        return cached

    out: dict[str, Any] = {
        "signal_db": str(SIGNAL_DB),
        "latest_trade_date": None,
        "latest_count": 0,
        "factor_series": [],
        "warnings": [],
    }
    try:
        conn = _connect(SIGNAL_DB)
        marks = ",".join("?" * len(SIGNAL_TYPES))
        row = conn.execute(
            f"""SELECT trade_date, COUNT(*) c FROM daily_signals
                WHERE signal_type IN ({marks})
                GROUP BY trade_date ORDER BY trade_date DESC LIMIT 1""",
            SIGNAL_TYPES,
        ).fetchone()
        conn.close()
        if row:
            out["latest_trade_date"] = row["trade_date"]
            out["latest_count"] = row["c"]
    except (SourceUnavailable, sqlite3.Error) as exc:
        out["warnings"].append(f"信号库不可读: {exc}")

    try:
        conn = _connect(ZEN_DB)
        rows = conn.execute(
            """SELECT substr(timestamp,1,10) d, COUNT(*) c
               FROM stock_1d_zen_factor
               WHERE fenxing_power > 0 AND timestamp >= date('now', '-45 day')
               GROUP BY d ORDER BY d"""
        ).fetchall()
        conn.close()
        out["factor_series"] = [{"date": r["d"], "nonnull": r["c"]} for r in rows]
        if rows:
            # 最新交易日那根 K 线是"进行中的笔"，分型必然为 NULL，不能拿它做健康判断。
            # 用「最近一个有分型的交易日」及其与近 20 日中位的比值来判断。
            last = rows[-1]
            out["latest_factor_date"] = last["d"]
            out["latest_factor_nonnull"] = last["c"]
            prior = [r["c"] for r in rows[-21:-1]]
            if prior:
                base = statistics.median(prior)
                out["factor_baseline"] = round(base)
                if last["c"] < base * 0.3:
                    out["warnings"].append(
                        "因子覆盖异常：%s 非空分型 %d 个，仅为近 20 日中位 %.0f 的 %.0f%%，"
                        "疑似因子层退化，池A 会凭空变少"
                        % (last["d"], last["c"], base, last["c"] / base * 100)
                    )
        else:
            out["latest_factor_nonnull"] = 0
            out["warnings"].append("近 45 天没有非空分型数据，因子层可能已失效")
    except (SourceUnavailable, sqlite3.Error) as exc:
        out["warnings"].append(f"因子库不可读: {exc}")

    # 策略自己写的运行快照：池 A→E 与当次运行状态
    out["snapshots"] = read_snapshots(20)
    out["latest_snapshot"] = (
        read_snapshot(out["latest_trade_date"]) if out.get("latest_trade_date") else None
    )

    _HEALTH_CACHE["at"] = now
    _HEALTH_CACHE["data"] = out
    return out


def latest_closes(codes: list[str], as_of: str | None = None) -> dict[str, float]:
    """每只股票的最新价（用于浮盈亏与距止损）。

    `as_of` 为空时优先取复要实时快照；指定历史日期或实时源不可用时回退本地库。
    """
    if not codes:
        return {}

    live: dict[str, float] = {}
    if not as_of:
        try:
            from app.repo import fuyao

            if fuyao.configured():
                live = {c: v["price"] for c, v in fuyao.snapshot_prices(codes).items()}
        except Exception:  # noqa: BLE001
            live = {}
    rest = [c for c in codes if c not in live]
    if not rest:
        return live

    conn = _connect(RAW_DB)   # 现价用真实成交价
    try:
        out: dict[str, float] = dict(live)
        for code in rest:
            sql = "SELECT close FROM stock_1d_kdata WHERE entity_id = ?"
            params: list[Any] = [_entity_id(code)]
            if as_of:
                sql += " AND substr(timestamp,1,10) <= ?"
                params.append(as_of)
            sql += " ORDER BY timestamp DESC LIMIT 1"
            row = conn.execute(sql, params).fetchone()
            if row and row["close"]:
                out[code] = _f(row["close"]) or 0.0
        return out
    finally:
        conn.close()


def all_tags(trade_date: str) -> list[str]:
    conn = _connect(SIGNAL_DB)
    try:
        marks = ",".join("?" * len(SIGNAL_TYPES))
        rows = conn.execute(
            f"""SELECT DISTINCT main_tag FROM daily_signals
                WHERE trade_date = ? AND signal_type IN ({marks})
                AND main_tag IS NOT NULL AND main_tag != ''""",
            (trade_date, *SIGNAL_TYPES),
        ).fetchall()
        return sorted(r["main_tag"] for r in rows)
    finally:
        conn.close()
