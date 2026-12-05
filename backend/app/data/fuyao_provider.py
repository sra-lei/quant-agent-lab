"""复要（同花顺）数据源适配器。

能力边界（已实测）：
* ✅ 行情快照/历史 K 线、涨跌停池与统计、连板天梯、热股榜、龙虎榜、交易日历、标的检索
* ❌ 资金流（个股/指数）、成交额预测 → 返回 `code=2004`（仅同花顺 AI 客户端）
* ❌ 公告 → 不提供

`announcements` 直接抛错而不是返回空列表：**「没有公告」和「拿不到公告」是两件事**。
"""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.contracts.schemas import Announcement, Bar, Fundamental, MarketBreadth
from app.data.base import ProviderError, ProviderHealth
from app.repo import fuyao

CST = timezone(timedelta(hours=8))


def _thscode(code: str) -> str:
    code = code.strip()
    if "." in code:
        return code.upper()
    if code.startswith(("60", "68", "90")):
        return f"{code}.SH"
    if code.startswith(("8", "4")):
        return f"{code}.BJ"
    return f"{code}.SZ"


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=CST).timestamp() * 1000)


class FuyaoProvider:
    name = "fuyao"

    # ------------------------------------------------------------------ 自检
    def health(self) -> ProviderHealth:
        if not fuyao.configured():
            return ProviderHealth(name=self.name, ok=False, detail="未配置 FUYAO_API_KEY")
        r = fuyao.health()
        return ProviderHealth(name=self.name, ok=bool(r["ok"]), detail=str(r["detail"]),
                              latency_ms=float(r["latency_ms"]))

    # ------------------------------------------------------------------ 行情
    def quotes(self, codes: list[str], start: date, end: date) -> dict[str, list[Bar]]:
        out: dict[str, list[Bar]] = {}
        for code in codes:
            try:
                items = fuyao.prices_historical(_thscode(code), _ms(start), _ms(end) + 86_399_000)
            except fuyao.FuyaoError as exc:
                raise ProviderError(f"{code}: {exc}") from exc
            bars: list[Bar] = []
            for it in items:
                ts = it.get("date_ms")
                if not ts:
                    continue
                d = datetime.fromtimestamp(ts / 1000, tz=CST).date()
                close = it.get("close_price")
                if close is None:
                    continue
                bars.append(Bar(
                    date=d, close=float(close),
                    open=it.get("open_price"), high=it.get("high_price"), low=it.get("low_price"),
                    volume=it.get("volume"), amount=it.get("turnover"),
                ))
            out[code] = bars
        return out

    # ------------------------------------------------------------------ 基本面
    def fundamentals(self, codes: list[str], period: str) -> dict[str, Fundamental]:
        """估值快照（PE/PB）。复要不给 ROE 等比率，未提供的字段保持 None。"""
        if not codes:
            return {}
        try:
            data = fuyao._get("/api/a-share/valuations/snapshot",
                              {"thscodes": ",".join(_thscode(c) for c in codes)}, kind="static") or {}
        except fuyao.FuyaoError as exc:
            raise ProviderError(f"估值快照失败: {exc}") from exc

        items = data.get("item") or []
        out: dict[str, Fundamental] = {}
        for it in items:
            raw = str(it.get("thscode") or "")
            code = raw.split(".")[0]
            out[code] = Fundamental(
                pe_ttm=it.get("pe_ttm"), pb=it.get("pb"),
                report_period=it.get("trade_date") or period,
            )
        return out

    # ------------------------------------------------------------------ 公告
    def announcements(self, codes: list[str], days: int) -> list[Announcement]:
        raise ProviderError("复要不提供公告数据（该 capability 未开放）")

    # ------------------------------------------------------------------ 市场宽度
    def market_breadth(self, on: date) -> MarketBreadth:
        """涨跌家数取全市场快照，涨跌停取涨停统计；拿不到的字段留 None。"""
        adv = dec = None
        try:
            snap = fuyao.prices_snapshot()
            if snap:
                adv = sum(1 for r in snap if (r.get("price_change_ratio_pct") or 0) > 0)
                dec = sum(1 for r in snap if (r.get("price_change_ratio_pct") or 0) < 0)
        except fuyao.FuyaoError:
            pass

        lu = ld = None
        try:
            stat = fuyao.limit_up_statistics(_ms(on))
            lu = stat.get("limit_up_stock_count")
            ld = (fuyao.limit_down_pool(_ms(on)).get("pagination") or {}).get("total")
        except fuyao.FuyaoError:
            pass

        return MarketBreadth(advancers=adv, decliners=dec, limit_up=lu, limit_down=ld,
                             turnover_rate=None)

    # ------------------------------------------------------------------ 特色数据
    def limit_stats(self, on: date | None = None, refresh: bool = False) -> dict[str, Any]:
        """涨停统计 + 三池，供总览页使用。`on=None` 表示取服务端最新交易日。"""
        ms = _ms(on) if on else None
        stat = fuyao.limit_up_statistics(ms, refresh=refresh)
        # 三池必须带具体交易日：不传 date_ms 时接口会返回空列表
        if ms is None:
            td = stat.get("trade_date")
            if td:
                ms = _ms(datetime.strptime(str(td), "%Y-%m-%d").date())
        up = fuyao.limit_up_pool(ms, size=50, refresh=refresh)
        down = fuyao.limit_down_pool(ms, size=50, refresh=refresh)
        broke = fuyao.limit_break_pool(ms, size=50, refresh=refresh)
        return {
            "stat": stat,
            "limit_up": up.get("item") or [],
            "limit_up_total": (up.get("pagination") or {}).get("total"),
            "limit_down": down.get("item") or [],
            "limit_down_total": (down.get("pagination") or {}).get("total"),
            "limit_break": broke.get("item") or [],
            "limit_break_total": (broke.get("pagination") or {}).get("total"),
        }
