"""Data provider protocol and shared types.

A provider is a dumb adapter: it fetches and shapes data, it does **not**
decide what is valid. Validation lives in `aggregator.py` so every source is
held to the same bar.
"""

from __future__ import annotations

from datetime import date
from typing import Protocol

from pydantic import BaseModel, Field

from app.contracts.schemas import Announcement, Bar, Fundamental, MarketBreadth


class ProviderError(RuntimeError):
    """Raised when a provider cannot serve a request (network, auth, limits)."""


class ProviderHealth(BaseModel):
    name: str
    ok: bool
    detail: str = ""
    latency_ms: float = 0.0


class RawBundle(BaseModel):
    """What a provider returns before quality checks."""

    source: str
    as_of: date
    bars: dict[str, list[Bar]] = Field(default_factory=dict)
    fundamentals: dict[str, Fundamental] = Field(default_factory=dict)
    announcements: list[Announcement] = Field(default_factory=list)
    breadth: MarketBreadth | None = None
    missing_fields: list[str] = Field(default_factory=list)


class DataProvider(Protocol):
    name: str

    def health(self) -> ProviderHealth: ...

    def quotes(self, codes: list[str], start: date, end: date) -> dict[str, list[Bar]]: ...

    def fundamentals(self, codes: list[str], period: str) -> dict[str, Fundamental]: ...

    def announcements(self, codes: list[str], days: int) -> list[Announcement]: ...

    def market_breadth(self, on: date) -> MarketBreadth: ...
