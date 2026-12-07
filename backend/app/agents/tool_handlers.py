"""工具实现层。

声明在 `tools.py`，实现在这里，两边用同一个 key 对齐。
设计约束：
1. 工具失败**不抛异常**，返回 `{"error": ...}` 让模型自己决定怎么应对
2. 返回值必须**裁剪**（只给必要的尾部数据），否则一次行情调用就能把上下文撑爆
3. 所有取数走 `DataProvider`，不直连网络——保证 mock 模式下也能跑通
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from statistics import mean
from typing import Any

from app.core.llm import get_llm
from app.core.logging import get_logger
from app.data.base import DataProvider, ProviderError

log = get_logger(__name__)

#: 返回给模型的最大条数，防止上下文爆炸
MAX_SERIES_ROWS = 10


@dataclass
class ToolContext:
    provider: DataProvider
    as_of: date
    reports_dir: Path = field(default_factory=lambda: Path("reports"))
    calls: list[dict] = field(default_factory=list)


# --------------------------------------------------------------------- helpers
def _clip_series(rows: list[dict]) -> list[dict]:
    return rows[-MAX_SERIES_ROWS:]


def _bar_to_dict(bar) -> dict:
    return {
        "date": bar.date.isoformat(),
        "open": bar.open,
        "high": bar.high,
        "low": bar.low,
        "close": bar.close,
        "volume": bar.volume,
    }


# -------------------------------------------------------------------- handlers
#: 指数代码 -> (名称, 交易所前缀)。这些代码在 tdx 等 provider 上返回的是坏数据，
#: 统一走本地指数库（strategy/sync_index_kline.py 同步）。
INDEX_CODES: dict[str, tuple[str, str]] = {
    "000300": ("沪深300", "sh"),
    "000905": ("中证500", "sh"),
    "000001": ("上证指数", "sh"),
    "399001": ("深证成指", "sz"),
    "399006": ("创业板指", "sz"),
}


def _index_bars(code: str, days: int) -> list[dict]:
    """从本地指数库取日线（升序）。库不存在或无数据时返回空列表。"""
    import os
    import sqlite3

    path = os.path.expanduser("~/zvt-home/data/em/em_index_1d_kdata.db")
    if not os.path.exists(path):
        return []
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT substr(timestamp,1,10), open, high, low, close, volume "
            "FROM index_1d_kdata WHERE code=? ORDER BY timestamp DESC LIMIT ?",
            (code, days),
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
    return [
        {"date": d, "open": o, "high": h, "low": lo, "close": c, "volume": v}
        for d, o, h, lo, c, v in reversed(rows)
    ]


def _local_stock_bars(code: str, days: int) -> list[dict]:
    """从本地不复权日线库取个股行情（升序）。没有则返回空列表。"""
    import os
    import sqlite3

    path = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")
    if not os.path.exists(path):
        return []
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT substr(timestamp,1,10), open, high, low, close, volume, turnover, change_pct "
            "FROM stock_1d_kdata WHERE code=? ORDER BY timestamp DESC LIMIT ?",
            (code, days),
        ).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()
    return [
        {"date": d, "open": o, "high": h, "low": lo, "close": c,
         "volume": v, "turnover": t, "change_pct": ch}
        for d, o, h, lo, c, v, t, ch in reversed(rows)
    ]


def _series_has_jump(rows: list[dict], limit: float = 0.21) -> str | None:
    """返回首个异常跳变的说明；没有异常返回 None。"""
    for prev, cur in zip(rows, rows[1:]):
        a, b = prev.get("close"), cur.get("close")
        if a and b and a > 0 and abs(b / a - 1) > limit:
            return f"{cur.get('date')} 较前一日 {b / a - 1:+.1%}"
    return None


def _market_quotes(ctx: ToolContext, args: dict) -> dict:
    code = str(args.get("code") or "").strip()
    if not code:
        return {"error": "缺少参数 code"}
    days = int(args.get("days") or 60)

    # 指数走本地指数库：provider 对指数代码会返回明显错误的价格序列
    # （例如 000300 返回 409.6、单日 +20%），不能喂给模型。
    if code in INDEX_CODES:
        bars = _index_bars(code, days)
        if not bars:
            return {"error": f"本地指数库没有 {code}（{INDEX_CODES[code][0]}）的日线，"
                             f"请先运行 strategy/sync_index_kline.py"}
        jump = _series_has_jump(bars)
        if jump:
            return {"error": f"指数序列存在异常跳变（{jump}），已拒绝返回",
                    "diagnostics": {"code": code, "days": len(bars)}}
        return {
            "code": code,
            "name": INDEX_CODES[code][0],
            "count": len(bars),
            "last_close": bars[-1]["close"],
            "recent": _clip_series(bars),
            "source": "local_index",
            "as_of": bars[-1]["date"],
        }

    # A 股个股：本地不复权日线优先（字段全、毫秒级、价格是真实价而非后复权）
    local = _local_stock_bars(code, days)
    if local:
        jump = _series_has_jump(local)
        if jump:
            return {"error": f"{code} 的本地行情序列存在异常跳变（{jump}），已拒绝返回",
                    "diagnostics": {"code": code, "count": len(local), "source": "local_kline"}}
        return {
            "code": code,
            "count": len(local),
            "last_close": local[-1]["close"],
            "change_pct": local[-1].get("change_pct"),
            "recent": _clip_series(local),
            "source": "local_kline",
            "price_basis": "不复权",
            "as_of": local[-1]["date"],
        }

    # 本地没有时，优先 TQLEX（全字段、快），再回退当前 provider
    start = ctx.as_of - timedelta(days=days * 2)
    jump_reason: str | None = None
    for source_name in ("tdx_tqlex", None):
        try:
            if source_name:
                from app.data.registry import get_provider
                prov = get_provider(source_name)
            else:
                prov = ctx.provider
            bars = prov.quotes([code], start, ctx.as_of).get(code) or []
        except Exception:  # noqa: BLE001 — 换源失败就继续回退
            continue
        if not bars:
            continue
        rows = [_bar_to_dict(b) for b in bars]
        jump = _series_has_jump(rows)
        if jump:
            jump_reason = f"{getattr(prov, 'name', source_name or 'provider')}：{jump}"
            continue
        return {
            "code": code,
            "count": len(bars),
            "last_close": bars[-1].close,
            "recent": _clip_series(rows),
            "source": getattr(prov, "name", source_name or "provider"),
            "as_of": ctx.as_of.isoformat(),
        }

    if jump_reason:
        return {"error": f"{code} 的行情序列存在异常跳变（{jump_reason}），已拒绝返回",
                "diagnostics": {"code": code, "source_chain": "local_kline -> tdx_tqlex -> provider"}}
    return {"error": f"{code} 无可用行情：本地库无数据，TQLEX 与当前数据源（{ctx.provider.name}）也未返回"}



def _market_fundamentals(ctx: ToolContext, args: dict) -> dict:
    code = str(args.get("code") or "").strip()
    if not code:
        return {"error": "缺少参数 code"}
    period = str(args.get("period") or f"{ctx.as_of.year}Q{(ctx.as_of.month - 1) // 3 or 4}")

    try:
        data = ctx.provider.fundamentals([code], period).get(code)
    except ProviderError as exc:
        return {"error": f"取财务数据失败：{exc}"}

    if data is None:
        return {"error": f"{code} 无财务数据（period={period}）"}

    return {"code": code, "period": period, **data.model_dump()}


def _market_announcements(ctx: ToolContext, args: dict) -> dict:
    code = str(args.get("code") or "").strip()
    days = int(args.get("days") or 90)
    if not code:
        return {"error": "缺少参数 code"}

    try:
        items = ctx.provider.announcements([code], days=days)
    except ProviderError as exc:
        return {"error": f"取公告失败：{exc}"}

    return {
        "code": code,
        "count": len(items),
        "items": [
            {"date": a.date.isoformat(), "type": a.type, "title": a.title}
            for a in items[:MAX_SERIES_ROWS]
        ],
    }


def _market_breadth(ctx: ToolContext, args: dict) -> dict:
    raw_date = args.get("date")
    on = ctx.as_of
    if raw_date:
        try:
            on = date.fromisoformat(str(raw_date)[:10])
        except ValueError:
            return {"error": f"日期格式不合法：{raw_date}"}

    # 优先复要：问小达返回的涨停家数是全市场股票数（5220），守卫会丢弃，
    # 也就是说这条路径在当前 provider 下其实是坏的。
    try:
        from app.repo import fuyao

        if fuyao.configured():
            ms = _fuyao_date_ms(args)
            stat = fuyao.limit_up_statistics(ms)
            snapped = fuyao.prices_snapshot()
            adv = sum(1 for r in snapped if (r.get("price_change_ratio_pct") or 0) > 0)
            dec = sum(1 for r in snapped if (r.get("price_change_ratio_pct") or 0) < 0)
            return {
                "date": stat.get("trade_date") or on.isoformat(),
                "advancers": adv,
                "decliners": dec,
                "limit_up": stat.get("limit_up_stock_count"),
                "limit_down": (fuyao.limit_down_pool(ms).get("pagination") or {}).get("total"),
                "turnover_rate": None,
                "source": "fuyao",
                "note": "涨跌停来自复要涨停统计；涨跌家数来自全市场快照（含 ST/科创/北交）",
            }
    except Exception:  # noqa: BLE001 - 复要失败要回退，不能直接报错
        pass

    try:
        breadth = ctx.provider.market_breadth(on)
    except ProviderError as exc:
        return {"error": f"取市场宽度失败：{exc}"}

    return {"date": on.isoformat(), **breadth.model_dump()}


def _ema(values: list[float], n: int) -> list[float]:
    if not values:
        return []
    k = 2 / (n + 1)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def _rsi(closes: list[float], n: int = 14) -> float | None:
    if len(closes) <= n:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        gains.append(max(d, 0.0))
        losses.append(max(-d, 0.0))
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for i in range(n, len(gains)):
        ag = (ag * (n - 1) + gains[i]) / n
        al = (al * (n - 1) + losses[i]) / n
    if al == 0:
        return 100.0
    return round(100 - 100 / (1 + ag / al), 2)


def _atr_adx(highs: list[float], lows: list[float], closes: list[float], n: int = 14) -> tuple[float | None, float | None]:
    if len(closes) <= n + 1:
        return None, None
    trs, pdms, ndms = [], [], []
    for i in range(1, len(closes)):
        tr = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        up = highs[i] - highs[i - 1]
        dn = lows[i - 1] - lows[i]
        trs.append(tr)
        pdms.append(up if (up > dn and up > 0) else 0.0)
        ndms.append(dn if (dn > up and dn > 0) else 0.0)
    atr = sum(trs[:n]) / n
    pdi_sum, ndi_sum = sum(pdms[:n]), sum(ndms[:n])
    dxs = []
    for i in range(n, len(trs)):
        atr = (atr * (n - 1) + trs[i]) / n
        pdi_sum = (pdi_sum * (n - 1) + pdms[i]) / n
        ndi_sum = (ndi_sum * (n - 1) + ndms[i]) / n
        if atr > 0:
            pdi = 100 * pdi_sum / atr
            ndi = 100 * ndi_sum / atr
            if pdi + ndi > 0:
                dxs.append(100 * abs(pdi - ndi) / (pdi + ndi))
    adx = None
    if dxs:
        adx = dxs[0]
        for dx in dxs[1:]:
            adx = (adx * (n - 1) + dx) / n
    return round(atr, 3), (round(adx, 2) if adx is not None else None)


def _calc_indicators(ctx: ToolContext, args: dict) -> dict:
    """技术指标（复刻 TradingAgents 的 technicals/indicators）。

    优先用本地后复权日线（与 calc.risk / calc.beta 同源），拿不到再退回 provider。
    指标是过去价格的变换，这里只做描述，不下买卖结论。
    """
    import math

    code = str(args.get("code") or "").strip()
    window = int(args.get("window") or 20)
    if not code:
        return {"error": "缺少参数 code"}

    basis = "hfq"
    try:
        from app.repo.zvt_local import default_store

        data = default_store().kline(code, 260)
        bars = data.get("bars") or []
        closes = [float(b["close"]) for b in bars]
        highs = [float(b["high"]) for b in bars]
        lows = [float(b["low"]) for b in bars]
        volumes = [float(b["volume"]) for b in bars]
        as_of = bars[-1]["date"] if bars else None
    except Exception:  # noqa: BLE001 — 本地库没有则退回 provider
        basis = "raw"
        try:
            bars = ctx.provider.quotes([code], ctx.as_of - timedelta(days=window * 3), ctx.as_of).get(code) or []
        except ProviderError as exc:
            return {"error": f"取行情失败：{exc}"}
        closes = [b.close for b in bars]
        highs = [b.high for b in bars]
        lows = [b.low for b in bars]
        volumes = [b.volume for b in bars]
        as_of = str(ctx.as_of)

    if len(closes) < 30:
        return {"error": f"{code} 数据不足（{len(closes)} 根），无法计算完整指标"}

    def ma(n: int) -> float | None:
        return round(mean(closes[-n:]), 4) if len(closes) >= n else None

    def pct(n: int) -> float | None:
        if len(closes) <= n or not closes[-1 - n]:
            return None
        return round(closes[-1] / closes[-1 - n] - 1, 4)

    ema12, ema26 = _ema(closes, 12), _ema(closes, 26)
    dif = [a - b for a, b in zip(ema12, ema26)]
    dea = _ema(dif, 9)
    hist = [(d - e) * 2 for d, e in zip(dif, dea)]

    m20 = ma(20)
    sd20 = (sum((c - m20) ** 2 for c in closes[-20:]) / 20) ** 0.5 if m20 else None
    atr, adx = _atr_adx(highs, lows, closes)

    k9 = [100 * (closes[i] - min(lows[i - 8 : i + 1])) / (max(highs[i - 8 : i + 1]) - min(lows[i - 8 : i + 1]))
          if max(highs[i - 8 : i + 1]) > min(lows[i - 8 : i + 1]) else 50.0
          for i in range(8, len(closes))]
    k_now = k9[-1] if k9 else None
    d_now = mean(k9[-3:]) if len(k9) >= 3 else None

    # 近 30 根内的穿越事件（日期 + 事件），只作证据
    events: list[dict] = []
    ma50_series = [mean(closes[i - 49 : i + 1]) if i >= 49 else None for i in range(len(closes))]
    ma200_series = [mean(closes[i - 199 : i + 1]) if i >= 199 else None for i in range(len(closes))]
    for i in range(max(1, len(closes) - 30), len(closes)):
        a, b = ma50_series[i - 1], ma50_series[i]
        c, d = ma200_series[i - 1], ma200_series[i]
        if None not in (a, b, c, d):
            if a <= c and b > d:
                events.append({"date": bars[i]["date"] if basis == "hfq" else None, "event": "MA50 上穿 MA200（金叉）"})
            elif a >= c and b < d:
                events.append({"date": bars[i]["date"] if basis == "hfq" else None, "event": "MA50 下穿 MA200（死叉）"})

    rsi = _rsi(closes)
    avg_vol = mean(volumes[-6:-1]) if len(volumes) >= 6 else 0
    return {
        "code": code,
        "as_of": as_of,
        "price_basis": basis,
        "bars": len(closes),
        "last_close": round(closes[-1], 4),
        "ma5": ma(5),
        "ma10": ma(10),
        "ma20": m20,
        "ma50": ma50_series[-1],
        "ma200": ma200_series[-1],
        "close_vs_ma20_pct": round((closes[-1] / m20 - 1) * 100, 2) if m20 else None,
        "rsi14": rsi,
        "macd": {
            "dif": round(dif[-1], 4),
            "dea": round(dea[-1], 4),
            "hist": round(hist[-1], 4),
            "state": "DIF 在 DEA 上方" if dif[-1] > dea[-1] else "DIF 在 DEA 下方",
        },
        "boll20": {
            "mid": m20,
            "upper": round(m20 + 2 * sd20, 4) if sd20 else None,
            "lower": round(m20 - 2 * sd20, 4) if sd20 else None,
        },
        "atr14": atr,
        "adx14": adx,
        "stoch": {"k": round(k_now, 2) if k_now is not None else None,
                   "d": round(d_now, 2) if d_now is not None else None},
        "ret5": pct(5),
        "ret20": pct(20),
        "ret60": pct(60),
        "volume_ratio": round(volumes[-1] / avg_vol, 3) if avg_vol else None,
        "recent_crossings": events[-5:],
        "window": window,
        "note": "指标为过去价格的变换，属证据而非买卖信号；MA200/ADX 需要足够长的历史，"
                "数据不足时对应字段为 null",
    }


def _calc_score(ctx: ToolContext, args: dict) -> dict:
    def clamp(value: float, lo: float = 0.0, hi: float = 1.0) -> float:
        return max(lo, min(hi, value))

    def pe_score(pe: float) -> float:
        if pe <= 0:
            return 0.3
        if pe <= 15:
            return 1.0
        if pe <= 25:
            return 0.7
        if pe <= 40:
            return 0.4
        return 0.1

    def roe_score(roe: float) -> float:
        if roe >= 0.20:
            return 1.0
        if roe >= 0.12:
            return 0.7
        if roe >= 0.06:
            return 0.4
        return 0.1

    def growth_score(g: float) -> float:
        if g >= 0.20:
            return 1.0
        if g >= 0.05:
            return 0.6
        if g >= 0:
            return 0.4
        return 0.1

    try:
        pe = float(args["pe"])
        roe = float(args["roe"])
        growth = float(args["growth"])
    except (KeyError, TypeError, ValueError):
        return {"error": "pe / roe / growth 三个参数都必须提供数值"}

    parts = {
        "pe": round(pe_score(pe), 3),
        "roe": round(roe_score(roe), 3),
        "growth": round(growth_score(growth), 3),
    }
    score = 0.4 * parts["pe"] + 0.3 * parts["roe"] + 0.3 * parts["growth"]
    return {"score": round(clamp(score), 3), "components": parts, "weights": {"pe": 0.4, "roe": 0.3, "growth": 0.3}}


def _llm_complete(ctx: ToolContext, args: dict) -> dict:
    prompt = str(args.get("prompt") or "").strip()
    if not prompt:
        return {"error": "缺少参数 prompt"}

    llm = get_llm(tier="cheap")
    try:
        result = llm.complete(
            system="你是投研助手，回答要具体、可核对，不确定就说不确定。",
            user=prompt[:4000],
        )
    except Exception as exc:  # noqa: BLE001
        return {"error": f"模型调用失败：{exc}"}

    return {"text": result.text[:4000], "model": llm.model, "tokens": result.tokens}


def _report_write(ctx: ToolContext, args: dict) -> dict:
    title = str(args.get("title") or "未命名报告").strip()
    body = str(args.get("body") or "").strip()
    if not body:
        return {"error": "缺少参数 body"}

    try:
        ctx.reports_dir.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^\w\u4e00-\u9fa5]+", "-", title)[:40] or "report"
        path = ctx.reports_dir / f"{ctx.as_of.isoformat()}-{slug}.md"
        path.write_text(f"# {title}\n\n{body}\n", encoding="utf-8")
    except OSError as exc:
        return {"error": f"写文件失败：{exc}"}

    return {"saved": True, "path": str(path), "bytes": len(body)}


def _zvt_kline(_ctx: ToolContext, args: dict[str, Any]) -> dict:
    code = str(args.get("code") or "").strip()
    if not code:
        return {"error": "缺少参数 code"}
    days = int(args.get("days") or 60)

    from app.repo.zvt_local import default_store

    try:
        data = default_store().kline(code, days)
    except RuntimeError as exc:
        return {"error": str(exc)}

    # 只回尾部若干根，防止一次把 60 天全塞进上下文
    bars = data.pop("bars", [])
    data["bars_tail"] = bars[-12:]
    return data


def _zvt_limit_board(_ctx: ToolContext, args: dict[str, Any]) -> dict:
    from app.repo.zvt_local import default_store, parse_date

    store = default_store()
    try:
        on = store.resolve_date(parse_date(args.get("date")))
        return store.limit_board(on)
    except RuntimeError as exc:
        return {"error": str(exc)}


def _zvt_breadth(_ctx: ToolContext, args: dict[str, Any]) -> dict:
    from app.repo.zvt_local import default_store, parse_date

    store = default_store()
    try:
        on = store.resolve_date(parse_date(args.get("date")))
        return store.breadth(on)
    except RuntimeError as exc:
        return {"error": str(exc)}


# ---------------------------------------------------------------- 复要（同花顺）
def _fuyao_date_ms(args: dict[str, Any]) -> int | None:
    """把 YYYY-MM-DD 转成北京时间当日 0 点的毫秒戳。

    缺省时回退到「最新交易日」——涨跌停三池不传日期会返回空列表，
    直接传 None 会静默拿到 0 条。
    """
    raw = str(args.get("date") or "").strip()
    if not raw:
        from app.repo import fuyao

        return fuyao.latest_trade_date_ms()
    from datetime import datetime, timedelta, timezone

    d = datetime.strptime(raw, "%Y-%m-%d").replace(tzinfo=timezone(timedelta(hours=8)))
    return int(d.timestamp() * 1000)


def _fuyao_limit_stats(_ctx: ToolContext, args: dict[str, Any]) -> dict:
    from app.repo import fuyao

    try:
        stat = fuyao.limit_up_statistics(_fuyao_date_ms(args))
    except fuyao.FuyaoError as exc:
        return {"error": str(exc)}

    out: dict[str, Any] = {"stat": stat}
    req = str(args.get("date") or "").strip()
    got = str(stat.get("trade_date") or "")
    if req and got and req != got:
        # 该接口忽略日期参数，永远返回最新交易日；不说明会被误当成历史数据
        out["warning"] = (
            f"limit-up-statistics 只返回最新交易日快照：请求 {req}，实际返回 {got}。"
            f"需要历史涨停/跌停家数请改用 limit_up_pool / limit_down_pool（这两个支持指定日期）。"
        )
    return out


def _fuyao_limit_up_pool(_ctx: ToolContext, args: dict[str, Any]) -> dict:
    from app.repo import fuyao

    size = min(int(args.get("size") or 50), 200)
    try:
        data = fuyao.limit_up_pool(_fuyao_date_ms(args), size=size)
    except fuyao.FuyaoError as exc:
        return {"error": str(exc)}
    items = data.get("item") or []

    # 服务端先做题材聚合与连板分布：模型不需要逐行读完 39 条也能拿到结构
    from collections import Counter

    themes: Counter[str] = Counter()
    for r in items:
        for tag in [x.strip() for x in str(r.get("limit_up_reason") or "").split("+") if x.strip()]:
            themes[tag] += 1
    boards: Counter[int] = Counter()
    for r in items:
        boards[int(r.get("continue_day_cnt") or 1)] += 1

    return {
        "total": (data.get("pagination") or {}).get("total"),
        "themes": [{"theme": t, "count": n} for t, n in themes.most_common(10)],
        "board_dist": {f"{k}板": v for k, v in sorted(boards.items(), reverse=True)},
        "items": [
            {
                "code": r.get("ticker"), "name": r.get("name"),
                "change_pct": r.get("price_change_ratio_pct"),
                "limit_up_time": r.get("limit_up_time"),
                "continue_day": r.get("continue_day_cnt"),
                "continue_day_text": r.get("continue_day_text"),
                "reason": r.get("limit_up_reason"),
                "seal_money": r.get("seal_money"),
                "open_times": r.get("open_times"),
            }
            for r in items[:20]        # 只回前 20 条，其余靠 themes/board_dist
        ],
    }


def _fuyao_limit_down_pool(_ctx: ToolContext, args: dict[str, Any]) -> dict:
    from app.repo import fuyao

    size = min(int(args.get("size") or 50), 200)
    try:
        down = fuyao.limit_down_pool(_fuyao_date_ms(args), size=size)
        broke = fuyao.limit_break_pool(_fuyao_date_ms(args), size=size)
    except fuyao.FuyaoError as exc:
        return {"error": str(exc)}
    return {
        "limit_down_total": (down.get("pagination") or {}).get("total"),
        "limit_down": [
            {"code": r.get("ticker"), "name": r.get("name"),
             "change_pct": r.get("price_change_ratio_pct"),
             "turnover_ratio": r.get("turnover_ratio_pct")}
            for r in (down.get("item") or [])[:15]
        ],
        "limit_break_total": (broke.get("pagination") or {}).get("total"),
        "limit_break": [
            {"code": r.get("ticker"), "name": r.get("name"),
             "change_pct": r.get("price_change_ratio_pct"),
             "open_times": r.get("open_times")}
            for r in (broke.get("item") or [])[:15]
        ],
    }


def _fuyao_ladder(_ctx: ToolContext, args: dict[str, Any]) -> dict:
    from app.repo import fuyao

    try:
        items = fuyao.limit_up_ladder()
    except fuyao.FuyaoError as exc:
        return {"error": str(exc)}
    return {"days": len(items), "items": items[:10]}


def _fuyao_index_quotes(_ctx: ToolContext, args: dict[str, Any]) -> dict:
    from app.repo import fuyao

    codes = args.get("codes") or ["000300.SH", "000905.SH", "000001.SH"]
    try:
        items = fuyao.index_snapshot([str(c) for c in codes])
    except fuyao.FuyaoError as exc:
        return {"error": str(exc)}
    return {
        "items": [
            {"code": r.get("thscode"), "last_price": r.get("last_price"),
             "change_pct": r.get("price_change_ratio_pct"),
             "open": r.get("open_price"), "high": r.get("high_price"),
             "low": r.get("low_price"), "prev": r.get("prev_price"),
             "turnover": r.get("turnover")}
            for r in items
        ]
    }


def _fuyao_hot_stocks(_ctx: ToolContext, args: dict[str, Any]) -> dict:
    from app.repo import fuyao

    period = str(args.get("period") or "day")
    limit = min(int(args.get("limit") or 30), 100)
    try:
        items = fuyao.hot_stock_list(period=period, limit=limit)
    except fuyao.FuyaoError as exc:
        return {"error": str(exc)}
    return {"period": period, "items": items}


def _fuyao_dragon_tiger(_ctx: ToolContext, args: dict[str, Any]) -> dict:
    from app.repo import fuyao

    board_type = str(args.get("board_type") or "all")
    size = min(int(args.get("size") or 50), 200)
    try:
        data = fuyao.dragon_tiger_list(board_type=board_type, size=size)
    except fuyao.FuyaoError as exc:
        return {"error": str(exc)}
    stocks = (data.get("stock_items") or [])[:20]
    return {
        "trade_date": data.get("trade_date"),
        "count": data.get("count"),
        "stock_count": data.get("stock_count"),
        "items": [
            {"code": r.get("ticker"), "name": r.get("name"),
             "change": r.get("change"),
             "concepts": [c.get("name") for c in (r.get("concept_list") or [])][:4]}
            for r in stocks
        ],
    }


# --------------------------------------------------- 复刻 TradingAgents 的计算工具
def _series_returns(closes: list[float]) -> list[float]:
    out = []
    for i in range(1, len(closes)):
        if closes[i - 1] > 0:
            out.append(closes[i] / closes[i - 1] - 1)
    return out


def _calc_risk(_ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """收益与风险指标（复刻 TradingAgents 的 returns_risk）。

    基于本地后复权日线，按交易日窗口计算；窗口不足的指标返回 None，
    不做外推、不填补。
    """
    import math
    import statistics as st

    code = str(args.get("code") or "").strip()
    days = int(args.get("days") or 250)
    rf = float(args.get("risk_free_annual_pct") or 2.0)
    if not code:
        return {"error": "缺少参数 code"}

    from app.repo.zvt_local import default_store

    try:
        data = default_store().kline(code, days + 1)
    except RuntimeError as exc:
        return {"error": str(exc)}

    bars = data.get("bars") or []
    closes = [float(b["close"]) for b in bars if b.get("close")]
    if len(closes) < 30:
        return {"error": f"{code} 日线不足 30 根（实际 {len(closes)}），无法计算风险指标"}

    rets = _series_returns(closes)
    if not rets:
        return {"error": f"{code} 无法计算日收益"}

    def window_return(n: int) -> float | None:
        if len(closes) <= n:
            return None
        return round(closes[-1] / closes[-1 - n] - 1, 4)

    vol = st.pstdev(rets) * math.sqrt(242)
    mean_r = st.fmean(rets)
    ann_ret = (closes[-1] / closes[0]) ** (242 / len(rets)) - 1 if closes[0] > 0 else None

    # 最大回撤与恢复
    peak, mdd, peak_i, trough_i = closes[0], 0.0, 0, 0
    for i, p in enumerate(closes):
        if p > peak:
            peak, peak_i = p, i
        dd = p / peak - 1
        if dd < mdd:
            mdd, trough_i = dd, i
    recovered = closes[-1] >= peak if trough_i else None

    rf_d = rf / 100 / 242
    excess = [r - rf_d for r in rets]
    sharpe = (st.fmean(excess) / st.pstdev(excess) * math.sqrt(242)) if st.pstdev(excess) > 0 else None
    downside = [r for r in rets if r < 0]
    sortino = None
    if len(downside) > 1 and st.pstdev(downside) > 0:
        sortino = st.fmean(excess) / st.pstdev(downside) * math.sqrt(242)

    srt = sorted(rets)
    k = max(0, int(len(srt) * 0.05) - 1)
    var95 = srt[k] if srt else None
    tail = srt[: k + 1]
    es95 = st.fmean(tail) if tail else None

    return {
        "code": code,
        "as_of": bars[-1]["date"],
        "bars": len(closes),
        "return_pct": {
            "5d": window_return(5) and round(window_return(5) * 100, 2),
            "20d": window_return(20) and round(window_return(20) * 100, 2),
            "60d": window_return(60) and round(window_return(60) * 100, 2),
            "120d": window_return(120) and round(window_return(120) * 100, 2),
            "250d": window_return(250) and round(window_return(250) * 100, 2),
            "total": round((closes[-1] / closes[0] - 1) * 100, 2),
        },
        "annualized_return_pct": round(ann_ret * 100, 2) if ann_ret is not None else None,
        "annualized_vol_pct": round(vol * 100, 2),
        "max_drawdown_pct": round(mdd * 100, 2),
        "drawdown_recovered": recovered,
        "sharpe": round(sharpe, 2) if sharpe is not None else None,
        "sortino": round(sortino, 2) if sortino is not None else None,
        "calmar": round(ann_ret / abs(mdd), 2) if (ann_ret is not None and mdd < 0) else None,
        "var95_daily_pct": round(var95 * 100, 2) if var95 is not None else None,
        "es95_daily_pct": round(es95 * 100, 2) if es95 is not None else None,
        "best_day_pct": round(max(rets) * 100, 2),
        "worst_day_pct": round(min(rets) * 100, 2),
        "mean_daily_pct": round(mean_r * 100, 3),
        "risk_free_annual_pct": rf,
        "note": "基于后复权日线；年化按 242 个交易日；历史窗口指标不代表未来",
    }


def _load_index_closes(code: str, days: int) -> dict[str, float]:
    """从本地指数库取收盘序列；没有则返回空字典。"""
    import os
    import sqlite3

    path = os.path.expanduser("~/zvt-home/data/em/em_index_1d_kdata.db")
    if not os.path.exists(path):
        return {}
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT substr(timestamp,1,10), close FROM index_1d_kdata "
            "WHERE code=? ORDER BY timestamp DESC LIMIT ?",
            (code, days),
        ).fetchall()
    except sqlite3.OperationalError:
        return {}
    finally:
        conn.close()
    return {d: float(c) for d, c in rows if c}


def _series_is_sane(closes: list[float]) -> tuple[bool, str]:
    """A 股单日涨跌幅不会超过 ±21%（含 ST/新股极端情形）；超出即认为序列有问题。"""
    if len(closes) < 2:
        return False, "序列过短"
    for a, b in zip(closes, closes[1:]):
        if a <= 0:
            return False, "存在非正价格"
        if abs(b / a - 1) > 0.21:
            return False, f"存在异常日涨跌幅 {b / a - 1:+.1%}"
    return True, ""


def _calc_beta(_ctx: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """个股相对基准的 beta / alpha / 相关系数（复刻 TradingAgents 的 beta）。

    基准优先从本地指数库取（000300/000905/000001/399001/399006），
    找不到才退回股票日线库——避免把「平安银行 000001」当成「上证指数」。
    序列先过 sanity 检查：出现单日 ±21% 以上的异常跳变直接拒绝，不喂给模型。
    """
    import statistics as st

    code = str(args.get("code") or "").strip()
    benchmark = str(args.get("benchmark") or "000300").strip()
    days = int(args.get("days") or 250)
    if not code:
        return {"error": "缺少参数 code"}

    from app.repo.zvt_local import default_store

    index_names = {
        "000300": "沪深300", "000905": "中证500", "000001": "上证指数",
        "399001": "深证成指", "399006": "创业板指",
    }

    store = default_store()
    try:
        stock_bars = store.kline(code, days)["bars"]
    except RuntimeError as exc:
        return {"error": str(exc)}

    bench_source = "index"
    bench_closes = _load_index_closes(benchmark, days) if benchmark in index_names else {}
    bench_name = index_names.get(benchmark, benchmark)
    if not bench_closes:
        bench_source = "stock"
        try:
            bench_closes = {b["date"]: float(b["close"]) for b in store.kline(benchmark, days)["bars"]}
            bench_name = benchmark
        except RuntimeError as exc:
            return {"error": f"基准不可用：{benchmark}（{exc}）"}

    a = {b["date"]: float(b["close"]) for b in stock_bars}
    m = bench_closes

    ok_a, why_a = _series_is_sane([a[d] for d in sorted(a)])
    ok_m, why_m = _series_is_sane([m[d] for d in sorted(m)])
    if not ok_a:
        return {"error": f"标的 {code} 价格序列异常：{why_a}"}
    if not ok_m:
        return {"error": f"基准 {benchmark} 价格序列异常：{why_m}，已拒绝计算相对收益"}

    dates = sorted(set(a) & set(m))
    if len(dates) < 30:
        return {"error": f"共同交易日不足 30 天（{len(dates)}），无法计算 beta"}

    ra, rm = [], []
    for i in range(1, len(dates)):
        if a[dates[i - 1]] > 0 and m[dates[i - 1]] > 0:
            ra.append(a[dates[i]] / a[dates[i - 1]] - 1)
            rm.append(m[dates[i]] / m[dates[i - 1]] - 1)
    if len(ra) < 30:
        return {"error": "有效收益样本不足"}

    ca, cm = st.fmean(ra), st.fmean(rm)
    var_m = st.pvariance(rm)
    cov = sum((x - ca) * (y - cm) for x, y in zip(ra, rm)) / len(ra)
    beta = cov / var_m if var_m > 0 else None
    alpha = (ca - (beta or 0) * cm) * 242 if beta is not None else None
    sd_a, sd_m = st.pstdev(ra), st.pstdev(rm)
    corr = cov / (sd_a * sd_m) if sd_a > 0 and sd_m > 0 else None

    # 守卫：个股与宽基指数的日收益相关性不应接近 0。
    # 实测本地库个股与沪深300 相关性中位数约 0.33，少数大票接近 0 —— 属于数据源特性，
    # 不是日期轴错位（本地与复要按日对齐相关 0.993，滞后扫描 0 最优）。
    # |ρ| < 0.1 视为不同源，直接拒绝；0.1~0.3 仍返回但标注低置信。
    if corr is not None and len(ra) >= 200 and abs(corr) < 0.1:
        return {
            "error": (f"个股与基准日收益相关性异常低（ρ={corr:.3f}，样本 {len(ra)}），"
                      f"本地行情与指数可能不同源或不同步，已拒绝给出 beta"),
            "diagnostics": {
                "code": code, "benchmark": benchmark,
                "correlation": round(corr, 3), "samples": len(ra),
                "as_of": dates[-1],
            },
        }

    stock_total = a[dates[-1]] / a[dates[0]] - 1
    bench_total = m[dates[-1]] / m[dates[0]] - 1

    low_conf = corr is not None and abs(corr) < 0.3
    return {
        "code": code,
        "benchmark": benchmark,
        "benchmark_name": bench_name,
        "low_confidence": low_conf,
        "confidence_note": ("与基准相关性偏低（|ρ|<0.3），beta 的解释力有限，"
                            "应结合个股自身波动与行业属性判断") if low_conf else "",
        "benchmark_source": bench_source,
        "as_of": dates[-1],
        "samples": len(ra),
        "beta": round(beta, 3) if beta is not None else None,
        "alpha_annual_pct": round(alpha * 100, 2) if alpha is not None else None,
        "correlation": round(corr, 3) if corr is not None else None,
        "stock_total_return_pct": round(stock_total * 100, 2),
        "benchmark_total_return_pct": round(bench_total * 100, 2),
        "excess_return_pct": round((stock_total - bench_total) * 100, 2),
        "stock_daily_vol_pct": round(sd_a * 100, 3),
        "benchmark_daily_vol_pct": round(sd_m * 100, 3),
        "note": "beta 基于日收益对齐后的共同交易日；基准取自本地指数库（不存在时回退股票日线）；"
                "出现单日 ±21% 以上异常跳变的序列会被拒绝",
    }


HANDLERS = {
    "market.quotes": _market_quotes,
    "market.fundamentals": _market_fundamentals,
    "market.announcements": _market_announcements,
    "market.breadth": _market_breadth,
    "zvt.kline": _zvt_kline,
    "zvt.limit_board": _zvt_limit_board,
    "zvt.breadth": _zvt_breadth,
    "fuyao.limit_stats": _fuyao_limit_stats,
    "fuyao.limit_up_pool": _fuyao_limit_up_pool,
    "fuyao.limit_down_pool": _fuyao_limit_down_pool,
    "fuyao.ladder": _fuyao_ladder,
    "fuyao.hot_stocks": _fuyao_hot_stocks,
    "fuyao.index_quotes": _fuyao_index_quotes,
    "fuyao.dragon_tiger": _fuyao_dragon_tiger,
    "calc.indicators": _calc_indicators,
    "calc.score": _calc_score,
    "calc.risk": _calc_risk,
    "calc.beta": _calc_beta,
    "llm.complete": _llm_complete,
    "report.write": _report_write,
}


def execute_tool(ctx: ToolContext, key: str, args: dict[str, Any]) -> dict:
    """执行一个工具，永远返回可 JSON 序列化的 dict（失败也在 dict 里说明）。"""
    handler = HANDLERS.get(key)
    if handler is None:
        result = {"error": f"未知工具 {key}"}
    else:
        try:
            result = handler(ctx, args or {})
        except Exception as exc:  # noqa: BLE001 - 工具失败不应中断整条链路
            log.warning("tool %s crashed: %s", key, exc)
            result = {"error": f"{key} 执行失败：{exc}"}

    ctx.calls.append({"tool": key, "args": args, "result": _truncate(result)})
    return result


def _truncate(payload: Any, limit: int = 1200) -> Any:
    """给 trace 用的轻量副本，避免把大对象塞进运行记录。"""
    text = json.dumps(payload, ensure_ascii=False, default=str)
    if len(text) <= limit:
        return payload
    return {"preview": text[:limit] + "…", "truncated": True}

