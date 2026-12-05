"""通达信「问小达」数据源适配器。

关于这个 Key：用户申请的是**问答词元**，它暴露的是单个自然语言工具
`tdx_wenda_quotes`（question + range + page/size），不是那套 tdx_quotes /
tdx_kline / tdx_screener 结构化工具。所以本适配器的工作方式是：

    把我们的数据需求**翻译成一句中文问句** → 解析返回的 headers/data 表格

实测能力边界（2026-11-13）：
- ✅ 收盘价序列（按日期出列）、成交量序列
- ✅ 基本面：市盈TTM / PB(MRQ) / 净资产收益率 / 营收同比
- ⚠️ 市场宽度：问法不稳定，可能返回涨幅榜而不是家数 → 解析失败就明确报错
- ❌ 公告：这个词元拿不到公告列表（返回的仍是行情行）→ 直接报 missing，不编造

解析失败的策略：抛 ProviderError，让 aggregator 记进 missing_fields，
绝不返回一个"看起来像"的假数据。
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any

from app.config import settings
from app.contracts.schemas import Announcement, Bar, Fundamental, MarketBreadth
from app.data.base import ProviderError, ProviderHealth
from app.data.mcp_streamable import McpStreamableClient

_DATE_RE = re.compile(r"(\d{4})[.\-/](\d{1,2})[.\-/](\d{1,2})")


# --------------------------------------------------------------------- parsing
def _split_header(header: str) -> tuple[str, date | None]:
    """'收盘价<br>2026.11.13' -> ('收盘价', date(2026,11,13))"""
    label = re.split(r"<br\s*/?>", str(header))[0]
    label = re.sub(r"\s+", "", label)
    match = _DATE_RE.search(str(header))
    parsed = None
    if match:
        try:
            parsed = date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            parsed = None
    return label, parsed


def _records(payload: Any) -> list[dict[str, Any]]:
    """{headers, data:[[...]]} -> [{header: value}]"""
    if not isinstance(payload, dict):
        return []
    headers = payload.get("headers") or []
    rows = payload.get("data") or []
    if not headers or not rows:
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        if isinstance(row, (list, tuple)) and len(row) == len(headers):
            out.append(dict(zip([str(h) for h in headers], row)))
    return out


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(str(value).replace(",", "").replace("%", ""))
    except (TypeError, ValueError):
        return None


def _find(record: dict[str, Any], *keywords: str) -> Any:
    for key, value in record.items():
        label = _split_header(key)[0]
        if all(k in label for k in keywords):
            return value
    return None


def _series(record: dict[str, Any], label_keyword: str) -> dict[date, float]:
    """从带日期的列里抽出 (日期 -> 数值)。"""
    out: dict[date, float] = {}
    for header, value in record.items():
        label, day = _split_header(header)
        if day is None or label_keyword not in label:
            continue
        num = _num(value)
        if num is not None:
            out[day] = num
    return out


# -------------------------------------------------------------------- provider
class TdxWendaProvider:
    name = "tdx_wenda"

    TOOL = "tdx_wenda_quotes"

    def __init__(self, endpoint: str | None = None, token: str | None = None) -> None:
        self.client = McpStreamableClient(
            endpoint or settings.tdx_mcp_endpoint,
            token or settings.tdx_mcp_token,
            header_name="tdx-api-key",
        )

    # ------------------------------------------------------------------ helpers
    def _ask(self, question: str, range_: str = "AG", size: int = 10) -> list[dict[str, Any]]:
        payload = self.client.call_tool(
            self.TOOL,
            {"question": question, "range": range_, "page": "1", "size": str(size)},
        )
        records = _records(payload)
        if not records:
            raise ProviderError(f"问小达未返回可解析表格：{question} -> {str(payload)[:160]}")
        return records

    def _days(self, start: date, end: date) -> int:
        """问小达单次最多稳定返回 20 个交易日，超过就返回空表或繁忙。"""
        span = (end - start).days
        return max(5, min(20, int(span * 5 / 7)))

    # ------------------------------------------------------------------- health
    def health(self) -> ProviderHealth:
        import time

        started = time.perf_counter()
        try:
            self._ask("贵州茅台600519最新价", size=1)
            return ProviderHealth(
                name=self.name, ok=True, detail="问小达 MCP 可用",
                latency_ms=(time.perf_counter() - started) * 1000,
            )
        except ProviderError as exc:
            return ProviderHealth(name=self.name, ok=False, detail=str(exc))

    # ------------------------------------------------------------------- quotes
    def quotes(self, codes: list[str], start: date, end: date) -> dict[str, list[Bar]]:
        days = self._days(start, end)
        out: dict[str, list[Bar]] = {}
        errors: list[str] = []

        for code in codes:
            try:
                closes = _series(self._ask(f"{code} 最近{days}个交易日收盘价", size=days)[0], "价")
            except ProviderError as exc:
                errors.append(f"{code}: {exc}")
                continue
            if not closes:
                errors.append(f"{code}: 收盘价列为空")
                continue

            # 成交量拿不到不致命：量能维度会降级，收盘价仍然是真实的
            volumes: dict[date, float] = {}
            try:
                volumes = _series(
                    self._ask(f"{code} 最近{days}个交易日成交量", size=days)[0], "成交量"
                )
            except ProviderError as exc:
                log.info("volume series unavailable for %s: %s", code, exc)

            out[code] = [
                Bar(date=day, close=value, volume=volumes.get(day))
                for day, value in sorted(closes.items())
            ]

        if not out:
            raise ProviderError("; ".join(errors)[:300] or "全部代码未取到行情")
        return out

    # ------------------------------------------------------------- fundamentals
    def fundamentals(self, codes: list[str], period: str) -> dict[str, Fundamental]:
        out: dict[str, Fundamental] = {}
        for code in codes:
            records = self._ask(f"{code} 市盈率TTM、市净率、净资产收益率、营业收入同比增长率", size=1)
            rec = records[0]

            roe = _num(_find(rec, "净资产收益率"))
            revenue_yoy = _num(_find(rec, "营业收入同比"))
            out[code] = Fundamental(
                pe_ttm=_num(_find(rec, "市盈(TTM)") or _find(rec, "市盈率TTM")),
                pb=_num(_find(rec, "PB")),
                roe=round(roe / 100, 6) if roe is not None else None,
                revenue_yoy=round(revenue_yoy / 100, 6) if revenue_yoy is not None else None,
                net_profit_yoy=None,  # 当前词元不返回净利同比
                report_period=period,
            )
        return out

    # ------------------------------------------------------------ announcements
    def announcements(self, codes: list[str], days: int) -> list[Announcement]:
        # 问答词元不提供公告检索，明确报错而不是返回空列表冒充"没有公告"
        raise ProviderError("问小达词元不提供公告数据（需结构化工具 key 或 Wind）")

    # ----------------------------------------------------------------- breadth
    def market_breadth(self, on: date) -> MarketBreadth:
        """涨停家数取返回体 meta.total —— 问小达对"涨停家数"问题回的是清单，清单长度就是家数。

        只有「今天」的问法能得到涨停清单；带上历史日期会被理解成别的语义，
        返回全市场股票数（实测 5216）。所以这里做两件事：
        1. 只支持当日查询，历史日期直接报错
        2. 对返回值做量级校验，>500 一律视为脏数据，不往上抛
        """
        if on != date.today():
            raise ProviderError(f"问小达只提供当日涨停家数，{on} 无法获取")

        payload = self.client.call_tool(
            self.TOOL,
            {"question": "今天沪深A股涨停家数是多少", "range": "AG", "page": "1", "size": "1"},
        )
        meta = (payload or {}).get("meta") or {}
        total = meta.get("total")
        if not isinstance(total, int) or total <= 0:
            raise ProviderError(f"未取到涨停家数：{str(payload)[:120]}")
        if total > 500:
            raise ProviderError(f"涨停家数异常（{total}），疑似返回了全市场计数，已丢弃")

        return MarketBreadth(limit_up=total)
