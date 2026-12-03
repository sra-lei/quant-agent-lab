"""本地 zvt 数据的只读仓库。

放在 ``app/repo`` 而不是 ``app/data``：这里读的是**别的进程已经算好并落库**
的结果，不联网、不采集、不产出 DataProvider 的标准化数据，
与 ``app/data`` 里的行情适配器职责不同。

云端跑过 zvt 全量同步，目录结构是「一个表一个 sqlite 文件」：

    {ZVT_DATA_DIR}/em/em_stock_1d_hfq_kdata.db   → stock_1d_hfq_kdata（后复权日线）
    {ZVT_DATA_DIR}/em/em_stock_meta.db           → stock / stock_industry
    {ZVT_DATA_DIR}/zvt/zvt_stock_1d_zen_factor.db→ stock_1d_zen_factor（缠论因子）

这些库是「别的进程在写」的，所以一律用 `mode=ro` 只读打开，
绝不加锁、绝不写入——避免和每日同步任务抢 sqlite 的写锁。

**为什么不用 zvt 的 ORM**：查询只需要三条 SQL，直接读 sqlite 又快又稳，
不用为读数据在 app 进程里起一套 zvt 的 recorder/context。
"""

from __future__ import annotations

import os
import sqlite3
import statistics
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.core.logging import get_logger

log = get_logger(__name__)

DEFAULT_DATA_DIR = "~/zvt-home/data"

#: 涨停判定容差：收盘价按分四舍五入后，涨幅会略低于理论值
LIMIT_EPS = 0.004

#: 连板回溯窗口（交易日）
STREAK_WINDOW = 21


def _limit_ratio(code: str, name: str = "") -> float:
    """按板块给涨跌停比例。ST 优先（5%）。"""
    upper = (name or "").upper()
    if "ST" in upper:
        return 0.05
    if code.startswith(("688", "689")):  # 科创板
        return 0.20
    if code.startswith("30"):  # 创业板
        return 0.20
    if code.startswith(("8", "4", "920")):  # 北交所
        return 0.30
    return 0.10


def _ro_connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    return conn


class ZvtLocalStore:
    """本地库只读访问器。所有方法失败都抛 RuntimeError，由工具层转成 error。"""

    def __init__(self, data_dir: str | None = None) -> None:
        raw = data_dir or os.environ.get("ZVT_DATA_DIR") or DEFAULT_DATA_DIR
        self.data_dir = Path(raw).expanduser()
        self.kline_db = self.data_dir / "em" / "em_stock_1d_hfq_kdata.db"
        self.meta_db = self.data_dir / "em" / "em_stock_meta.db"
        self.zen_db = self.data_dir / "zvt" / "zvt_stock_1d_zen_factor.db"

    # ------------------------------------------------------------------ health
    def available(self) -> bool:
        return self.kline_db.is_file()

    def stats(self) -> dict[str, Any]:
        if not self.available():
            raise RuntimeError(f"本地 zvt 库不存在：{self.kline_db}")
        with _ro_connect(self.kline_db) as conn:
            row = conn.execute(
                "select min(timestamp) as first_day, max(timestamp) as last_day, "
                "count(distinct entity_id) as stocks, count(*) as bars "
                "from stock_1d_hfq_kdata"
            ).fetchone()
        return {
            "first_day": (row["first_day"] or "")[:10],
            "last_day": (row["last_day"] or "")[:10],
            "stocks": row["stocks"],
            "bars": row["bars"],
        }

    # ------------------------------------------------------------------- dates
    def _recent_days(self, limit: int) -> list[str]:
        with _ro_connect(self.kline_db) as conn:
            rows = conn.execute(
                "select distinct timestamp from stock_1d_hfq_kdata "
                "order by timestamp desc limit ?",
                (limit,),
            ).fetchall()
        return [r["timestamp"][:10] for r in reversed(rows)]

    def resolve_date(self, value: str | None) -> str:
        """把用户给的日期对齐到 <= 它的最近一个交易日；缺省用库里的最新日。"""
        days = self._recent_days(400)
        if not days:
            raise RuntimeError("本地 zvt 库里没有任何日线数据")
        if not value:
            return days[-1]
        target = value[:10]
        candidates = [d for d in days if d <= target]
        if not candidates:
            raise RuntimeError(f"{target} 早于本地库最早交易日 {days[0]}")
        return candidates[-1]

    # ------------------------------------------------------------------- names
    def _name_map(self) -> dict[str, dict[str, str]]:
        if not self.meta_db.is_file():
            return {}
        out: dict[str, dict[str, str]] = {}
        with _ro_connect(self.meta_db) as conn:
            for row in conn.execute("select code, name from stock"):
                out[row["code"]] = {"name": row["name"] or "", "industry": ""}
            try:
                for row in conn.execute("select code, industry from stock_industry"):
                    if row["code"] in out:
                        out[row["code"]]["industry"] = row["industry"] or ""
            except sqlite3.Error as exc:
                log.warning("stock_industry read failed: %s", exc)
        return out

    # ------------------------------------------------------------------- kline
    def kline(self, code: str, days: int = 60) -> dict[str, Any]:
        code = str(code).strip()
        limit = max(5, min(int(days or 60), 250))

        with _ro_connect(self.kline_db) as conn:
            rows = conn.execute(
                "select code, open, high, low, close, volume, turnover, timestamp "
                "from stock_1d_hfq_kdata where code = ? "
                "order by timestamp desc limit ?",
                (code, limit),
            ).fetchall()

        if not rows:
            raise RuntimeError(f"本地库没有 {code} 的日线数据")

        bars = [
            {
                "date": r["timestamp"][:10],
                "open": round(r["open"] or 0, 2),
                "high": round(r["high"] or 0, 2),
                "low": round(r["low"] or 0, 2),
                "close": round(r["close"] or 0, 2),
                "volume": round(r["volume"] or 0),
            }
            for r in reversed(rows)
        ]

        meta = self._name_map().get(code, {})
        result: dict[str, Any] = {
            "code": code,
            "name": meta.get("name", ""),
            "industry": meta.get("industry", ""),
            "bars": bars,
            "bars_count": len(bars),
            "period": f"{bars[0]['date']} ~ {bars[-1]['date']}",
        }
        zen = self.zen_snapshot(code)
        if zen:
            result["zen"] = zen
        return result

    def zen_snapshot(self, code: str) -> dict[str, Any]:
        """缠论最新状态（有 zen factor 库时才有）。"""
        if not self.zen_db.is_file():
            return {}
        try:
            with _ro_connect(self.zen_db) as conn:
                row = conn.execute(
                    "select timestamp, current_direction, duan_state, bi_di, bi_ding, "
                    "bi_value, current_zhongshu_y0, current_zhongshu_y1, zhongshu "
                    "from stock_1d_zen_factor where entity_id = ? "
                    "order by timestamp desc limit 1",
                    (f"stock_{'sh' if code.startswith('6') else 'sz'}_{code}",),
                ).fetchone()
        except sqlite3.Error as exc:  # 因子库可能正在被写
            log.warning("zen factor read failed: %s", exc)
            return {}

        if row is None:
            return {}
        return {
            "as_of": (row["timestamp"] or "")[:10],
            "current_direction": row["current_direction"] or "",
            "duan_state": row["duan_state"] or "",
            "bi_ding": bool(row["bi_ding"]),
            "bi_di": bool(row["bi_di"]),
            "bi_value": row["bi_value"],
            "zhongshu": [row["current_zhongshu_y0"], row["current_zhongshu_y1"]],
        }

    # ------------------------------------------------------------- full market
    def _market_rows(self, on: str, window: int) -> dict[str, list[tuple]]:
        """只在需要连板回溯时才拉多日数据（默认 21 天 × 4400 只 ≈ 9 万行，很慢）。"""
        days = self._recent_days(400)
        if on not in days:
            raise RuntimeError(f"{on} 不是本地库里的交易日")
        idx = days.index(on)
        start = days[max(0, idx - window + 1)]
        end = f"{on} 23:59:59"

        with _ro_connect(self.kline_db) as conn:
            rows = conn.execute(
                "select code, timestamp, close, high, low, open, turnover, volume "
                "from stock_1d_hfq_kdata where timestamp >= ? and timestamp <= ? "
                "order by code, timestamp",
                (start, end),
            ).fetchall()

        series: dict[str, list[tuple]] = {}
        for r in rows:
            series.setdefault(r["code"], []).append(
                (
                    r["timestamp"][:10],
                    r["close"] or 0.0,
                    r["high"] or 0.0,
                    r["low"] or 0.0,
                    r["open"] or 0.0,
                    r["turnover"] or 0.0,
                    r["volume"] or 0.0,
                )
            )
        return series

    def _streaks(self, codes: list[str], on: str) -> dict[str, int]:
        """只对今天涨停的股票回溯连板数，避免全市场扫 21 天。"""
        if not codes:
            return {}
        days = self._recent_days(400)
        idx = days.index(on)
        start = days[max(0, idx - STREAK_WINDOW + 1)]
        placeholders = ",".join("?" for _ in codes)
        with _ro_connect(self.kline_db) as conn:
            rows = conn.execute(
                f"select code, timestamp, close from stock_1d_hfq_kdata "
                f"where code in ({placeholders}) and timestamp >= ? and timestamp <= ? "
                f"order by code, timestamp",
                (*codes, start, f"{on} 23:59:59"),
            ).fetchall()

        names = self._name_map()
        grouped: dict[str, list[float]] = {}
        for r in rows:
            grouped.setdefault(r["code"], []).append(r["close"] or 0.0)

        out: dict[str, int] = {}
        for code, closes in grouped.items():
            lim = _limit_ratio(code, names.get(code, {}).get("name", ""))
            streak = 0
            for i in range(len(closes) - 1, 0, -1):
                prev = closes[i - 1]
                if prev and closes[i] / prev - 1 >= lim - LIMIT_EPS:
                    streak += 1
                else:
                    break
            out[code] = streak
        return out

    def limit_board(self, on: str, top: int = 30) -> dict[str, Any]:
        """涨停梯队 / 炸板 / 面王 / 涨跌家数 —— 游资复盘的核心数据。"""
        # 只取「前一交易日 + 当日」两天算涨跌幅和炸板；连板另外按需回溯
        series = self._market_rows(on, window=2)
        names = self._name_map()

        limit_up_stocks: list[dict[str, Any]] = []
        broken: list[dict[str, Any]] = []
        faces: list[dict[str, Any]] = []
        up = down = flat = 0
        limit_down_count = 0
        changes: list[float] = []
        total_turnover = 0.0

        for code, bars in series.items():
            if len(bars) < 2 or bars[-1][0] != on:
                continue
            name = names.get(code, {}).get("name", "")
            industry = names.get(code, {}).get("industry", "")
            lim = _limit_ratio(code, name)

            closes = [b[1] for b in bars]
            prev = closes[-2]
            if not prev:
                continue
            change = closes[-1] / prev - 1
            high_change = bars[-1][2] / prev - 1
            turnover = bars[-1][5]

            changes.append(change)
            total_turnover += turnover
            if change > 0.001:
                up += 1
            elif change < -0.001:
                down += 1
            else:
                flat += 1

            is_limit_up = change >= lim - LIMIT_EPS
            is_limit_down = change <= -lim + LIMIT_EPS
            if is_limit_down:
                limit_down_count += 1

            if is_limit_up:
                limit_up_stocks.append(
                    {
                        "code": code,
                        "name": name,
                        "industry": industry,
                        "streak": 0,  # 下面统一回溯
                        "change_pct": round(change * 100, 2),
                        "turnover": round(turnover / 1e8, 2),
                    }
                )
            elif high_change >= lim - LIMIT_EPS:
                # 摸过涨停但没封住
                broken.append(
                    {
                        "code": code,
                        "name": name,
                        "change_pct": round(change * 100, 2),
                        "high_pct": round(high_change * 100, 2),
                    }
                )

            if high_change >= 0.05:
                drawdown = (bars[-1][2] - closes[-1]) / bars[-1][2] if bars[-1][2] else 0
                faces.append(
                    {
                        "code": code,
                        "name": name,
                        "drawdown_pct": round(drawdown * 100, 2),
                        "change_pct": round(change * 100, 2),
                    }
                )

        streaks = self._streaks([s["code"] for s in limit_up_stocks], on)
        for item in limit_up_stocks:
            item["streak"] = streaks.get(item["code"], 1)

        limit_up_stocks.sort(key=lambda x: (-x["streak"], -x["turnover"]))
        broken.sort(key=lambda x: -x["high_pct"])
        faces.sort(key=lambda x: -x["drawdown_pct"])

        ladder: dict[str, int] = {}
        for s in limit_up_stocks:
            key = f"{s['streak']}板"
            ladder[key] = ladder.get(key, 0) + 1

        seal_rate = (
            len(limit_up_stocks) / (len(limit_up_stocks) + len(broken))
            if (limit_up_stocks or broken)
            else 0.0
        )

        return {
            "date": on,
            "breadth": {
                "advancers": up,
                "decliners": down,
                "unchanged": flat,
                "limit_up": len(limit_up_stocks),
                "limit_down": limit_down_count,
                "median_change_pct": round(statistics.median(changes) * 100, 2) if changes else 0.0,
                "total_turnover_yi": round(total_turnover / 1e8, 0),
            },
            "ladder": dict(sorted(ladder.items(), key=lambda kv: -int(kv[0][:-1]))),
            "highest_streak": max((s["streak"] for s in limit_up_stocks), default=0),
            "seal_rate": round(seal_rate, 3),
            "broken_count": len(broken),
            "face_king": faces[0] if faces else None,
            "limit_up_stocks": limit_up_stocks[:top],
            "broken_samples": broken[:10],
            "universe": len(changes),
        }

    def breadth(self, on: str) -> dict[str, Any]:
        """只要市场宽度时用它，返回结构比 limit_board 轻。"""
        board = self.limit_board(on, top=1)
        return {
            "date": board["date"],
            **board["breadth"],
            "highest_streak": board["highest_streak"],
            "seal_rate": board["seal_rate"],
            "broken_count": board["broken_count"],
        }


def default_store() -> ZvtLocalStore:
    return ZvtLocalStore()


def today_str() -> str:
    return date.today().isoformat()


def parse_date(value: Any) -> str:
    """允许 '2026-11-12' / '20261112' / datetime，统一成 YYYY-MM-DD。"""
    if isinstance(value, (date, datetime)):
        return value.strftime("%Y-%m-%d")
    text = str(value or "").strip()
    if not text:
        return today_str()
    text = text.replace("/", "-").replace(".", "-")
    if len(text) == 8 and text.isdigit():
        return f"{text[:4]}-{text[4:6]}-{text[6:]}"
    return text[:10]
