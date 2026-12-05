"""Provider registry — the only place that knows concrete provider names."""

from __future__ import annotations

from app.config import settings
from app.data.base import DataProvider
from app.data.mock import MockProvider


def get_provider(name: str | None = None) -> DataProvider:
    key = (name or settings.data_provider or "mock").lower()
    if key == "mock":
        return MockProvider()
    if key == "tdx_tqlex":
        from app.data.tdx_tqlex import TdxTqlexProvider

        return TdxTqlexProvider()
    if key == "wind_mcp":
        from app.data.wind_mcp import WindMcpProvider

        return WindMcpProvider()
    if key == "fuyao":
        from app.data.fuyao_provider import FuyaoProvider

        return FuyaoProvider()
    if key == "tdx_wenda":
        from app.data.tdx_wenda import TdxWendaProvider

        return TdxWendaProvider()
    raise ValueError(f"unknown data provider: {key!r} (expected mock|tdx_wenda|tdx_tqlex|wind_mcp)")


def available_providers() -> list[str]:
    return ["mock", "fuyao", "tdx_wenda", "tdx_tqlex", "wind_mcp"]
