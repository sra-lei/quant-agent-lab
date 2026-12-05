"""Wind MCP adapter (local WindPy + community wind-mcp server).

Deployment constraint: the Wind terminal only runs on Windows and the key must
never leave that machine. The backend therefore talks to this adapter over the
LAN or a tunnel — see docs/04-数据源接入.md.

成本说明：走本机终端额度，边际成本为 0；不要用 AIFin Market 的 WIND_API_KEY
（那是独立计费服务），除非明确要切换。
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from app.config import settings
from app.contracts.schemas import Bar, Fundamental
from app.data.base import ProviderError, ProviderHealth
from app.data.mcp_client import McpHttpClient

# Wind 指标代码 → 我们的字段
_FIELDS_WSD = "open,high,low,close,volume,amt"
_FIELDS_WSS = "pe_ttm,pb,roe,west_netprofit_yoy,west_sales_yoy"


class WindMcpProvider:
    name = "wind_mcp"

    TOOL_WSD = "wind_wsd"  # 时间序列
    TOOL_WSS = "wind_wss"  # 截面

    def __init__(self, endpoint: str | None = None, token: str | None = None) -> None:
        self.client = McpHttpClient(
            endpoint or settings.wind_mcp_endpoint, token or settings.wind_mcp_token
        )

    def health(self) -> ProviderHealth:
        import time

        started = time.perf_counter()
        try:
            self.client.call_tool(
                self.TOOL_WSS,
                {"codes": "600519.SH", "fields": "pe_ttm", "options": f"tradeDate={_fmt(date.today())}"},
            )
            return ProviderHealth(
                name=self.name, ok=True, latency_ms=(time.perf_counter() - started) * 1000
            )
        except ProviderError as exc:
            return ProviderHealth(name=self.name, ok=False, detail=str(exc))

    def quotes(self, codes: list[str], start: date, end: date) -> dict[str, list[Bar]]:
        out: dict[str, list[Bar]] = {}
        for code in codes:
            raw = self.client.call_tool(
                self.TOOL_WSD,
                {
                    "codes": _wind_code(code),
                    "fields": _FIELDS_WSD,
                    "options": f"startDate={_fmt(start)};endDate={_fmt(end)}",
                },
            )
            rows = _rows(raw)
            series: list[Bar] = []
            for row in rows:
                try:
                    series.append(
                        Bar(
                            date=_to_date(row.get("date") or row.get("DATES")),
                            open=float(row.get("open", 0) or 0),
                            high=float(row.get("high", 0) or 0),
                            low=float(row.get("low", 0) or 0),
                            close=float(row.get("close", 0) or 0),
                            volume=float(row.get("volume", 0) or 0),
                            amount=float(row.get("amt", 0) or 0),
                        )
                    )
                except (TypeError, ValueError):
                    continue
            out[code] = series
        return out

    def fundamentals(self, codes: list[str], period: str) -> dict[str, Fundamental]:
        out: dict[str, Fundamental] = {}
        for code in codes:
            raw = self.client.call_tool(
                self.TOOL_WSS,
                {
                    "codes": _wind_code(code),
                    "fields": _FIELDS_WSS,
                    "options": f"tradeDate={_fmt(date.today())}",
                },
            )
            row = (_rows(raw) or [{}])[0]
            out[code] = Fundamental(
                pe_ttm=_num(row.get("pe_ttm")),
                pb=_num(row.get("pb")),
                roe=_num(row.get("roe")),
                revenue_yoy=_num(row.get("west_sales_yoy")),
                net_profit_yoy=_num(row.get("west_netprofit_yoy")),
                report_period=period,
            )
        return out

    def announcements(self, codes: list[str], days: int) -> list:
        # 公告走通达信更全；Wind 侧不重复实现，交由 aggregator 记 missing。
        raise ProviderError("wind_mcp does not provide announcements; use tdx_mcp")


# --------------------------------------------------------------------- helpers
def _wind_code(code: str) -> str:
    code = code.strip().upper()
    if "." in code:
        return code
    if code.startswith(("6", "9")):
        return f"{code}.SH"
    if code.startswith(("4", "8")):
        return f"{code}.BJ"
    return f"{code}.SZ"


def _fmt(d: date) -> str:
    return d.strftime("%Y%m%d")


def _to_date(value: Any) -> date:
    if isinstance(value, date):
        return value
    text = str(value or "")[:10].replace("/", "-")
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return date.today() - timedelta(days=1)


def _num(value: Any) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _rows(raw: Any) -> list[dict[str, Any]]:
    if isinstance(raw, list):
        return [x for x in raw if isinstance(x, dict)]
    if isinstance(raw, dict):
        for key in ("data", "Data", "items", "rows"):
            if isinstance(raw.get(key), list):
                return [x for x in raw[key] if isinstance(x, dict)]
    return []
