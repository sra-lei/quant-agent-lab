"""Snapshot assembly + data quality guard.

Every provider is held to the same bar. Nothing is silently filled with zeros:
missing data becomes `null` plus an entry in `quality.missing_fields`, and the
downstream agents are required to mention it.
"""

from __future__ import annotations

from datetime import date

from app.config import settings
from app.contracts.schemas import (
    Bar,
    Fundamental,
    MarketBreadth,
    MarketSnapshot,
    Quality,
)
from app.core.logging import get_logger
from app.data.base import DataProvider, ProviderError

log = get_logger(__name__)

ANOMALY_PCT = 0.20


def build_snapshot(
    codes: list[str],
    as_of: date,
    provider: DataProvider,
    run_id: str,
    lookback_days: int = 60,
) -> MarketSnapshot:
    quality = Quality()
    universe = codes[: settings.max_universe]

    bars: dict[str, list[Bar]] = {}
    fundamentals: dict[str, Fundamental] = {}
    announcements = []
    breadth: MarketBreadth | None = None

    # ---- quotes (required) -------------------------------------------------
    try:
        bars = provider.quotes(universe, as_of.replace(year=as_of.year - 1), as_of)
    except ProviderError as exc:
        log.warning("quotes failed", extra={"extra_fields": {"provider": provider.name, "err": str(exc)}})
        bars = {}
        quality.missing_fields.append("bars")

    # ---- fundamentals ------------------------------------------------------
    try:
        period = f"{as_of.year}Q{(as_of.month - 1) // 3 or 4}"
        fundamentals = provider.fundamentals(universe, period)
    except ProviderError as exc:
        log.info("fundamentals unavailable: %s", exc)
        quality.missing_fields.append("fundamentals")

    # ---- announcements -----------------------------------------------------
    try:
        announcements = provider.announcements(universe, days=90)
    except ProviderError as exc:
        log.info("announcements unavailable: %s", exc)
        quality.missing_fields.append("announcements")

    # ---- breadth -----------------------------------------------------------
    try:
        breadth = provider.market_breadth(as_of)
    except ProviderError as exc:
        log.info("breadth unavailable: %s", exc)
        quality.missing_fields.append("breadth")

    # ---- guards ------------------------------------------------------------
    for code in universe:
        series = bars.get(code) or []
        if not series:
            quality.missing_fields.append(f"{code}.bars")
            continue
        if code not in fundamentals:
            quality.missing_fields.append(f"{code}.fundamentals")
        for i in range(1, len(series)):
            prev, cur = series[i - 1].close, series[i].close
            if prev and abs(cur / prev - 1) > ANOMALY_PCT:
                quality.anomalies.append(
                    {
                        "code": code,
                        "field": "close",
                        "reason": f"{series[i].date} 单日变动 {cur / prev - 1:.1%}，疑似复权异常",
                    }
                )
        last_date = series[-1].date
        if (as_of - last_date).days > 4:
            quality.stale = True

    if not bars:
        quality.stale = True

    return MarketSnapshot(
        snapshot_id=f"snap_{as_of.strftime('%Y%m%d')}_{run_id[-6:]}",
        as_of=as_of,
        source=provider.name,
        universe=universe,
        bars=bars,
        breadth=breadth or MarketBreadth(),
        fundamentals=fundamentals,
        announcements=announcements,
        quality=quality,
    )
