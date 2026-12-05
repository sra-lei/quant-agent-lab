"""通达信 TQLEX 结构化数据源适配器。

与 `tdx_wenda` 的区别
--------------------
* `tdx_wenda` 走 MCP（`https://mcp.tdx.com.cn:3001/mcp`），服务端**只有 1 个工具**
  `tdx_wenda_quotes`，靠自然语言提问、再解析返回的文本表格。
* 本模块走 TQLEX HTTP API（`http://tdxhub.icfqs.com:7615/TQLEX`），**按 Entry 路由**，
  返回结构化 JSON，字段固定、速度快一个数量级。

认证
----
Header `token: <TDX-xxx>`，与问小达用的是同一个 token（已验证）。

已验证能力（2026-12-03）
------------------------
| 能力 | Entry | 状态 |
|---|---|---|
| 实时行情 | `TdxShare.PBHQInfo` | ✅ 含 PE(TTM)、每股净资产、换手率、总市值 |
| 日线历史 | `TdxShare.PBFXT` | ✅ 单页最多 700 根，可用 Startxh 翻页 |
| 基本面 | `TdxSharePCCW.tdxf10_gg_ybpj` | ✅ `{Params:[code, "yzyq"]}` 可取盈利预测 |
| 公告 | — | ❌ 通达信不提供，直接抛错 |
| 市场宽度 | — | ❌ 无直接接口，直接抛错 |

⚠️ 复权参数 `TQFlag` 实测**不生效**：`0`（不复权）与 `12`（后复权）返回同一组数值，
   恒为不复权。所以本适配器只提供不复权价，后复权仍由 akshare 负责。

⚠️ 已知坑：Entry 名 ≠ 工具名，不要根据工具名猜 Entry；三种请求体格式不能混用。
"""

from __future__ import annotations

import json
import time
from datetime import date, datetime
from typing import Any

import httpx

from app.config import settings
from app.contracts.schemas import Announcement, Bar, Fundamental, MarketBreadth
from app.core.logging import get_logger
from app.data.base import ProviderError, ProviderHealth

log = get_logger(__name__)

#: 单页最多返回的 K 线根数（服务端实测上限 ~700）
PAGE_SIZE = 700
#: 最多翻几页，防止一次请求把上下文和内存打爆
MAX_PAGES = 3

#: PBFXT 的周期参数
PERIOD_DAILY = 4


def setcode_of(code: str) -> int:
    """0=深市 1=沪市 2=北交所。"""
    code = code.strip()
    if code.startswith("6"):
        return 1
    if code.startswith(("4", "8")):
        return 2
    return 0


class TdxTqlexProvider:
    name = "tdx_tqlex"

    def __init__(self, endpoint: str | None = None, token: str | None = None) -> None:
        self.endpoint = (endpoint or settings.tdx_tqlex_endpoint).rstrip("/")
        self.token = token or settings.tdx_mcp_token
        self._client = httpx.Client(timeout=20.0, headers={
            "Content-Type": "application/json",
            "token": self.token,
        })

    # ------------------------------------------------------------ 基础请求
    def _post(self, entry: str, body: dict[str, Any], retries: int = 1) -> Any:
        url = f"{self.endpoint}?Entry={entry}"
        last: Exception | None = None
        for attempt in range(retries + 1):
            try:
                resp = self._client.post(url, content=json.dumps(body))
                resp.raise_for_status()
                data = resp.json()
                if isinstance(data, dict) and data.get("ErrorCode") not in (None, 0):
                    raise ProviderError(
                        "TQLEX %s 返回错误码 %s：%s"
                        % (entry, data.get("ErrorCode"), str(data)[:160])
                    )
                return data
            except Exception as exc:  # noqa: BLE001
                last = exc
                if attempt < retries:
                    time.sleep(0.4)
        raise ProviderError(f"TQLEX 请求失败（{entry}）：{type(last).__name__}: {last}")

    # ------------------------------------------------------------ 健康检查
    def health(self) -> ProviderHealth:
        try:
            data = self._post("TdxShare.PBHQInfo", {
                "Head": {"Target": "0", "CharSet": "UTF8"},
                "Code": "600519", "Setcode": "1",
                "HasHQInfo": "1", "HasExtInfo": "1", "BspNum": "1",
                "HasProInfo": "0", "HasCalcInfo": "0", "HasCwInfo": "0", "HasStatInfo": "0",
            })
            hq = data.get("HQInfo") or {}
            now = hq.get("Now")
            if now is None:
                raise ProviderError("返回体缺 HQInfo.Now")
            return ProviderHealth(name=self.name, ok=True, detail=f"600519 现价 {now}")
        except Exception as exc:  # noqa: BLE001
            return ProviderHealth(name=self.name, ok=False, detail=str(exc)[:200])

    # ------------------------------------------------------------ 行情
    def _kline_page(self, code: str, startxh: int, want: int) -> list[list[str]]:
        data = self._post("TdxShare.PBFXT", {
            "Head": {"Target": 0, "CharSet": "UTF8"},
            "Code": code, "Setcode": setcode_of(code),
            "Period": PERIOD_DAILY, "Startxh": startxh, "WantNum": want,
            "TQFlag": 0,           # 实测 0 与 12 等价，恒为不复权
            "MPData": 0, "HasAttachInfo": 1, "HasLtgb": 0,
            "ForRefresh": 0, "HasIpoPrice": 0,
        })
        items = data.get("ListItem") or []
        return [row.get("Item") or [] for row in items]

    def quotes(self, codes: list[str], start: date, end: date) -> dict[str, list[Bar]]:
        """按区间取日线（不复权）。单页 700 根，超过则用 Startxh 往前翻。"""
        out: dict[str, list[Bar]] = {}
        for code in codes:
            rows: list[list[str]] = []
            offset = 0
            for _ in range(MAX_PAGES):
                page = self._kline_page(code, offset, PAGE_SIZE)
                if not page:
                    break
                rows = page + rows
                oldest = page[0][0] if page else ""
                # 已经覆盖到 start 就停
                if oldest and oldest <= start.strftime("%Y%m%d"):
                    break
                if len(page) < PAGE_SIZE:
                    break
                offset += PAGE_SIZE

            bars: list[Bar] = []
            for item in rows:
                if not item or len(item) < 6:
                    continue
                try:
                    d = datetime.strptime(str(item[0]), "%Y%m%d").date()
                except ValueError:
                    continue
                if d < start or d > end:
                    continue
                bars.append(Bar(
                    date=d,
                    close=float(item[5]),
                    open=float(item[2]),
                    high=float(item[3]),
                    low=float(item[4]),
                    volume=float(item[8]) if len(item) > 8 else None,
                    amount=float(item[6]) if len(item) > 6 else None,
                ))
            out[code] = sorted(bars, key=lambda b: b.date)
        return out

    # ------------------------------------------------------------ 基本面
    def fundamentals(self, codes: list[str], period: str) -> dict[str, Fundamental]:
        """取当前快照的 PE(TTM) 与 PB。

        ⚠️ TQLEX 的行情接口给的是**即时估值**，与 `period` 无关；ROE 与同比增速
        该接口不提供，一律返回 None（不拿 0 冒充）。需要分报告期数据时改用
        F10 `TdxSharePCCW.tdxf10_gg_ybpj`（已验证可达，但列语义需另行确认）。
        """
        out: dict[str, Fundamental] = {}
        for code in codes:
            data = self._post("TdxShare.PBHQInfo", {
                "Head": {"Target": "0", "CharSet": "UTF8"},
                "Code": code, "Setcode": str(setcode_of(code)),
                "HasHQInfo": "1", "HasExtInfo": "1", "BspNum": "0",
                "HasProInfo": "1", "HasCalcInfo": "0", "HasCwInfo": "0", "HasStatInfo": "0",
            })
            hq = data.get("HQInfo") or {}
            ext = data.get("ExtInfo") or {}
            pro = data.get("ProInfo") or {}

            pe = _f(pro.get("PETTM")) or _f(ext.get("SYL"))
            price = _f(hq.get("Now")) or _f(hq.get("Close"))
            bvps = _f(ext.get("MGJZC"))          # 每股净资产
            pb = round(price / bvps, 4) if price and bvps else None

            out[code] = Fundamental(
                pe_ttm=round(pe, 4) if pe else None,
                pb=pb,
                roe=None,                 # 该接口不提供，留空
                revenue_yoy=None,
                net_profit_yoy=None,
                report_period="TTM" if pe else None,
            )
        return out

    # ------------------------------------------------------------ 不支持的能力
    def announcements(self, codes: list[str], days: int) -> list[Announcement]:
        raise ProviderError("TQLEX 不提供公告数据（通达信无此接口，需另找交易所/巨潮）")

    def market_breadth(self, on: date) -> MarketBreadth:
        raise ProviderError("TQLEX 无全市场宽度接口（NLPSE:InfoSelectV2 返回的是逐股指标，不是聚合值）")


def _f(value: Any) -> float | None:
    try:
        f = float(value)
        return f if f != 0 else None
    except (TypeError, ValueError):
        return None
