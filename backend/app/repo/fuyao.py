"""复要（同花顺数据）HTTP 客户端。

仅做三件事：带 key 调接口、统一错误、短 TTL 缓存。
不做数据加工——加工放在调用方或 `app/data/fuyao_provider.py`。

接口约定（见 https://fuyao.aicubes.cn/llms-full.txt）：
* 鉴权头 `X-api-key`
* 统一信封 `{code, message, request_id, data}`；`code != 0` 即业务失败
* `code=2001` key 无效、`2003` 无权限、`2004` 该数据仅限同花顺 AI 客户端
* 时间戳为毫秒；日期参数为 `yyyyMMdd`

**注意**：资金流、指数资金流、成交额预测在 `code=2004` 这一档，本 key 用不了。
已实测，不要再试。
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from app.config import settings
from app.core import cache




class FuyaoError(RuntimeError):
    """复要接口调用失败。`code` 为业务错误码，网络错误时为 None。"""

    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


def configured() -> bool:
    return bool(settings.fuyao_api_key)


def _get(path: str, params: dict[str, Any] | None = None, kind: str = "daily",
         refresh: bool = False) -> Any:
    """带两级缓存的 GET。

    `kind` 决定 TTL：static（24h）/ daily（盘中 60s，收盘锁定）/ intraday（盘中 30s）。
    """
    if not configured():
        raise FuyaoError("未配置 FUYAO_API_KEY")

    params = {k: v for k, v in (params or {}).items() if v is not None}
    key = path + "?" + urllib.parse.urlencode(sorted(params.items()))

    def _fetch() -> Any:
        return _request(path, params)

    data, _meta = cache.memo("fuyao", key, _fetch, kind=kind, refresh=refresh)
    return data


def _request(path: str, params: dict[str, Any]) -> Any:
    url = settings.fuyao_base_url.rstrip("/") + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-api-key": settings.fuyao_api_key,
                                               "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:  # 429 等
        raise FuyaoError(f"HTTP {exc.code}: {exc.read().decode()[:120]}", code=None) from exc
    except Exception as exc:  # noqa: BLE001
        raise FuyaoError(f"{type(exc).__name__}: {exc}") from exc

    code = body.get("code")
    if code != 0:
        raise FuyaoError(body.get("message") or f"业务错误 code={code}", code=code)

    return body.get("data")


# ------------------------------------------------------------------ 元信息
def health() -> dict[str, Any]:
    """最轻量的一次实调，用于设置页自检。"""
    t0 = time.time()
    try:
        data = _get("/api/meta/tickers/search", {"q": "600519", "limit": 1}, kind="static")
        items = (data or {}).get("item") or []
        return {"ok": True, "latency_ms": round((time.time() - t0) * 1000, 1),
                "detail": f"标的检索正常（{items[0]['name'] if items else '空结果'}）"}
    except FuyaoError as exc:
        return {"ok": False, "latency_ms": round((time.time() - t0) * 1000, 1),
                "detail": str(exc)}


def search(q: str) -> list[dict[str, Any]]:
    return (_get("/api/meta/tickers/search", {"q": q, "limit": 10}, kind="static") or {}).get("item") or []


def trading_days(start: str, end: str) -> list[str]:
    data = _get("/api/a-share/calendar/trading-days", {"start_date": start, "end_date": end}, kind="static") or {}
    return [str(i["date"]) for i in data.get("item") or []]


# ------------------------------------------------------------------ 行情
def prices_snapshot() -> list[dict[str, Any]]:
    """全市场快照（约 5500 条），用于统计涨跌家数。"""
    return (_get("/api/a-share/prices/snapshot", {}, kind="intraday") or {}).get("item") or []


def snapshot_prices(codes: list[str]) -> dict[str, dict[str, Any]]:
    """从全市场快照里挑出指定代码的现价与昨收（快照本身有 60s 缓存）。"""
    if not codes:
        return {}
    want = {str(c) for c in codes}
    out: dict[str, dict[str, Any]] = {}
    try:
        items = prices_snapshot()
    except FuyaoError:
        return {}
    for r in items:
        ticker = str(r.get("ticker") or "")
        if ticker not in want:
            continue
        price = r.get("last_price")
        pct = r.get("price_change_ratio_pct")
        if price is None:
            continue
        prev = price
        if pct is not None and (1 + float(pct) / 100) != 0:
            prev = float(price) / (1 + float(pct) / 100)
        out[ticker] = {"price": float(price), "prev_close": float(prev), "date": "实时快照"}
    return out


def index_snapshot(thscodes: list[str]) -> list[dict[str, Any]]:
    """指数行情快照（沪深300/中证500/上证指数等）。"""
    if not thscodes:
        return []
    data = _get("/api/a-share-index/prices/snapshot",
                {"thscodes": ",".join(thscodes)}, kind="intraday") or {}
    return data.get("item") or []


def prices_historical(thscode: str, start_ms: int, end_ms: int, adjust: str = "forward") -> list[dict[str, Any]]:
    data = _get("/api/a-share/prices/historical", {
        "thscode": thscode, "interval": "1d", "start": start_ms, "end": end_ms, "adjust": adjust,
    }, kind="static") or {}
    return data.get("item") or []


# ------------------------------------------------------------------ 涨跌停
def latest_trade_date_ms() -> int | None:
    """取最新的 A 股交易日毫秒戳。

    涨跌停三池**不传日期会返回空列表**，所以调用前必须先拿到具体交易日。
    """
    from datetime import datetime, timedelta, timezone

    try:
        st = limit_up_statistics(None)
    except FuyaoError:
        return None
    td = st.get("trade_date")
    if not td:
        return None
    d = datetime.strptime(str(td), "%Y-%m-%d").replace(tzinfo=timezone(timedelta(hours=8)))
    return int(d.timestamp() * 1000)


def limit_up_statistics(date_ms: int | None = None, refresh: bool = False) -> dict[str, Any]:
    """封板率、涨停数、炸板数、连板档位与晋级率。"""
    return _get("/api/a-share/special-data/limit-up-statistics",
                {"date_ms": date_ms}, kind="daily", refresh=refresh) or {}


def limit_up_pool(date_ms: int | None = None, size: int = 200,
                  refresh: bool = False) -> dict[str, Any]:
    return (_get("/api/a-share/special-data/limit-up-pool",
                 {"date_ms": date_ms, "page": 1, "size": size,
                  "sort_field": "continue_day_cnt", "sort_dir": "desc"},
                 kind="daily", refresh=refresh) or {})


def limit_down_pool(date_ms: int | None = None, size: int = 200,
                    refresh: bool = False) -> dict[str, Any]:
    return (_get("/api/a-share/special-data/limit-down-pool",
                 {"date_ms": date_ms, "page": 1, "size": size},
                 kind="daily", refresh=refresh) or {})


def limit_break_pool(date_ms: int | None = None, size: int = 200,
                     refresh: bool = False) -> dict[str, Any]:
    return (_get("/api/a-share/special-data/limit-break-pool",
                 {"date_ms": date_ms, "page": 1, "size": size},
                 kind="daily", refresh=refresh) or {})


def limit_up_ladder() -> list[dict[str, Any]]:
    return (_get("/api/a-share/special-data/limit-up-ladder", {}, kind="daily") or {}).get("item") or []


# ------------------------------------------------------------------ 特色数据
def hot_stock_list(period: str = "day", limit: int = 30) -> list[dict[str, Any]]:
    return (_get("/api/a-share/special-data/hot-stock-list", {"period": period, "limit": limit}, kind="daily") or {}).get("item") or []


def dragon_tiger_list(board_type: str = "all", size: int = 100) -> dict[str, Any]:
    return (_get("/api/a-share/special-data/dragon-tiger-list",
                 {"board_type": board_type, "size": size}, kind="daily") or {})
