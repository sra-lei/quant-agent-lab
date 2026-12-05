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
def _market_quotes(ctx: ToolContext, args: dict) -> dict:
    code = str(args.get("code") or "").strip()
    if not code:
        return {"error": "缺少参数 code"}
    days = int(args.get("days") or 60)
    start = ctx.as_of - timedelta(days=days * 2)

    try:
        bars = ctx.provider.quotes([code], start, ctx.as_of).get(code) or []
    except ProviderError as exc:
        return {"error": f"取行情失败：{exc}"}

    if not bars:
        return {"error": f"{code} 无行情数据"}

    return {
        "code": code,
        "count": len(bars),
        "last_close": bars[-1].close,
        "recent": _clip_series([_bar_to_dict(b) for b in bars]),
        "source": ctx.provider.name,
        "as_of": ctx.as_of.isoformat(),
    }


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


def _calc_indicators(ctx: ToolContext, args: dict) -> dict:
    code = str(args.get("code") or "").strip()
    window = int(args.get("window") or 20)
    if not code:
        return {"error": "缺少参数 code"}

    try:
        bars = ctx.provider.quotes([code], ctx.as_of - timedelta(days=window * 3), ctx.as_of).get(code) or []
    except ProviderError as exc:
        return {"error": f"取行情失败：{exc}"}

    closes = [b.close for b in bars]
    volumes = [b.volume for b in bars]
    if len(closes) < 6:
        return {"error": f"{code} 数据不足，无法计算指标"}

    def ma(n: int) -> float | None:
        return round(mean(closes[-n:]), 4) if len(closes) >= n else None

    def pct(n: int) -> float | None:
        if len(closes) <= n or not closes[-1 - n]:
            return None
        return round(closes[-1] / closes[-1 - n] - 1, 4)

    avg_vol = mean(volumes[-6:-1]) if len(volumes) >= 6 else 0
    return {
        "code": code,
        "last_close": closes[-1],
        "ma5": ma(5),
        "ma10": ma(10),
        "ma20": ma(20),
        "ret5": pct(5),
        "ret20": pct(20),
        "volume_ratio": round(volumes[-1] / avg_vol, 3) if avg_vol else None,
        "window": window,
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
