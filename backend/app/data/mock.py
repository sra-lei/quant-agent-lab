"""Deterministic mock provider.

Same code + same date always produces the same series, so tests and demos are
reproducible. Never presented as real data: every snapshot built from here is
tagged `source="mock"` and the UI shows a demo badge.
"""

from __future__ import annotations

import hashlib
import random
from datetime import date, timedelta

from app.contracts.schemas import Announcement, Bar, Fundamental, MarketBreadth
from app.data.base import ProviderHealth

_BASE_PRICE = {
    "600519": 1690.0,
    "000858": 138.0,
    "300750": 246.0,
    "601318": 54.0,
    "000001": 11.2,
}


def _seed(code: str, day: date) -> int:
    raw = f"{code}:{day.isoformat()}".encode()
    return int(hashlib.sha256(raw).hexdigest()[:8], 16)


def _base_price(code: str) -> float:
    if code in _BASE_PRICE:
        return _BASE_PRICE[code]
    rnd = random.Random(code)
    return round(rnd.uniform(8, 220), 2)


class MockProvider:
    name = "mock"

    def health(self) -> ProviderHealth:
        return ProviderHealth(name=self.name, ok=True, detail="deterministic mock data", latency_ms=0.0)

    def trading_days(self, end: date, count: int) -> list[date]:
        days: list[date] = []
        cursor = end
        while len(days) < count:
            if cursor.weekday() < 5:
                days.append(cursor)
            cursor -= timedelta(days=1)
        return list(reversed(days))

    def quotes(self, codes: list[str], start: date, end: date) -> dict[str, list[Bar]]:
        out: dict[str, list[Bar]] = {}
        days = self.trading_days(end, 60)
        for code in codes:
            price = _base_price(code)
            rnd = random.Random(_seed(code, end))
            series: list[Bar] = []
            for day in days:
                drift = rnd.uniform(-0.025, 0.028)
                open_ = round(price * (1 + rnd.uniform(-0.01, 0.01)), 2)
                close = round(price * (1 + drift), 2)
                high = round(max(open_, close) * (1 + abs(rnd.uniform(0, 0.012))), 2)
                low = round(min(open_, close) * (1 - abs(rnd.uniform(0, 0.012))), 2)
                volume = round(rnd.uniform(5e5, 5e6), 0)
                series.append(
                    Bar(
                        date=day,
                        open=open_,
                        high=high,
                        low=low,
                        close=close,
                        volume=volume,
                        amount=round(volume * close, 0),
                    )
                )
                price = close
            out[code] = series
        return out

    def fundamentals(self, codes: list[str], period: str) -> dict[str, Fundamental]:
        out: dict[str, Fundamental] = {}
        for code in codes:
            rnd = random.Random(f"fund:{code}:{period}")
            out[code] = Fundamental(
                pe_ttm=round(rnd.uniform(8, 45), 2),
                pb=round(rnd.uniform(0.8, 9.0), 2),
                roe=round(rnd.uniform(0.02, 0.34), 4),
                revenue_yoy=round(rnd.uniform(-0.15, 0.45), 4),
                net_profit_yoy=round(rnd.uniform(-0.25, 0.55), 4),
                report_period=period,
            )
        return out

    def announcements(self, codes: list[str], days: int) -> list[Announcement]:
        kinds = ["业绩预告", "分红", "回购", "股东减持", "重大合同"]
        out: list[Announcement] = []
        for code in codes:
            rnd = random.Random(f"ann:{code}:{days}")
            if rnd.random() < 0.35:
                out.append(
                    Announcement(
                        code=code,
                        date=date.today(),
                        type=rnd.choice(kinds),
                        title=f"{code} 模拟公告",
                    )
                )
        return out

    def market_breadth(self, on: date) -> MarketBreadth:
        rnd = random.Random(f"breadth:{on.isoformat()}")
        return MarketBreadth(
            advancers=rnd.randint(1500, 3200),
            decliners=rnd.randint(1200, 3200),
            limit_up=rnd.randint(10, 90),
            limit_down=rnd.randint(0, 25),
            turnover_rate=round(rnd.uniform(0.006, 0.02), 4),
        )
