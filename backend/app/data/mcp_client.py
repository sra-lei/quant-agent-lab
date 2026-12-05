"""Minimal MCP-over-HTTP client.

Speaks JSON-RPC 2.0 `tools/call`, which is what FastMCP-based servers (both the
community `tdx-mcp` and `wind-mcp`) expose. Kept dependency-light: httpx only.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from app.core.logging import get_logger
from app.data.base import ProviderError

log = get_logger(__name__)


class McpHttpClient:
    def __init__(self, endpoint: str, token: str = "", timeout: float = 30.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.token = token
        self.timeout = timeout

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        if not self.endpoint:
            raise ProviderError("MCP endpoint is not configured")

        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"

        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        }
        try:
            resp = httpx.post(self.endpoint, json=payload, headers=headers, timeout=self.timeout)
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:  # noqa: BLE001 - surfaced as ProviderError to callers
            raise ProviderError(f"mcp call {name!r} failed: {exc}") from exc

        if "error" in data:
            raise ProviderError(f"mcp tool {name!r} error: {data['error']}")

        result = data.get("result") or {}
        content = result.get("content")
        if isinstance(content, list) and content:
            texts = [c.get("text", "") for c in content if isinstance(c, dict)]
            joined = "\n".join(t for t in texts if t)
            return _maybe_json(joined)
        return _maybe_json(result)


def _maybe_json(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return value
