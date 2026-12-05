"""MCP Streamable HTTP 客户端（通达信问小达等远程服务用）。

与 `mcp_client.McpHttpClient` 的区别：
- 走完整 MCP 生命周期：initialize → notifications/initialized → tools/list | tools/call
- 维护 `Mcp-Session-Id`
- 解析 SSE（服务端以 `event: message\\ndata: {...}` 返回）
- 对"服务暂时繁忙"这类业务错误做退避重试

旧客户端保留不动：本地 FastMCP 服务（wind-mcp）是简单的 JSON-RPC，不需要握手。
"""

from __future__ import annotations

import json
import time
from typing import Any

import httpx

from app.core.logging import get_logger
from app.data.base import ProviderError

log = get_logger(__name__)

PROTOCOL_VERSION = "2024-11-05"
_RETRY_HINTS = ("繁忙", "稍后重试", "timeout", "超时", "rate limit", "429", "502", "503")


def _parse_payload(raw: str) -> dict:
    """SSE 或纯 JSON，两种都吃。"""
    text = raw.strip()
    if not text:
        return {}
    if text.startswith("{"):
        return json.loads(text)
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            chunk = line[5:].strip()
            if chunk and chunk != "[DONE]":
                try:
                    return json.loads(chunk)
                except json.JSONDecodeError:
                    continue
    raise ProviderError(f"无法解析 MCP 响应：{text[:200]}")


def _content_to_value(result: dict) -> Any:
    content = result.get("content")
    if isinstance(content, list) and content:
        texts = [c.get("text", "") for c in content if isinstance(c, dict)]
        joined = "\n".join(t for t in texts if t)
        try:
            return json.loads(joined)
        except (TypeError, ValueError):
            return joined
    return result


def _error_text(result: dict) -> str:
    """从 isError 的 content 里抠出可读错误信息。"""
    content = result.get("content")
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict):
                text = str(item.get("text") or "")
                if text:
                    try:
                        parsed = json.loads(text)
                        err = parsed.get("error") if isinstance(parsed, dict) else None
                        if isinstance(err, dict):
                            return str(err.get("message") or err)
                    except (TypeError, ValueError):
                        pass
                    return text
    return ""


class McpStreamableClient:
    def __init__(
        self,
        endpoint: str,
        token: str = "",
        header_name: str = "tdx-api-key",
        timeout: float = 60.0,
        max_retries: int = 3,
        min_interval: float = 0.6,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.token = token
        self.header_name = header_name
        self.timeout = timeout
        self.max_retries = max_retries
        self.min_interval = min_interval
        self.session_id: str | None = None
        self._initialized = False
        self._last_call_at = 0.0

    # ------------------------------------------------------------------ transport
    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            headers[self.header_name] = self.token
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        return headers

    def _post(self, payload: dict) -> tuple[str, dict | None]:
        if not self.endpoint:
            raise ProviderError("MCP endpoint 未配置")

        try:
            resp = httpx.post(self.endpoint, json=payload, headers=self._headers(), timeout=self.timeout)
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"MCP 请求失败：{exc}") from exc

        sid = resp.headers.get("Mcp-Session-Id")
        if sid:
            self.session_id = sid

        if resp.status_code >= 400:
            raise ProviderError(f"MCP HTTP {resp.status_code}: {resp.text[:200]}")

        if not resp.text.strip():
            return sid or "", None
        return sid or "", _parse_payload(resp.text)

    # ------------------------------------------------------------------ lifecycle
    def initialize(self) -> dict:
        _, data = self._post(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "quant-agent-lab", "version": "0.1.0"},
                },
            }
        )
        if not data or "result" not in data:
            raise ProviderError(f"MCP initialize 失败：{str(data)[:200]}")

        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        except ProviderError:
            # 通知失败不阻塞：有些服务端对无 id 的请求返回 202/空体
            pass

        self._initialized = True
        log.info("mcp session established: %s", self.session_id)
        return data["result"]

    def _ensure(self) -> None:
        if not self._initialized:
            self.initialize()

    # --------------------------------------------------------------------- tools
    def list_tools(self) -> list[dict]:
        self._ensure()
        _, data = self._post({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        return ((data or {}).get("result") or {}).get("tools") or []

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        self._ensure()

        last_error = ""
        for attempt in range(self.max_retries + 1):
            # 简单节流：问小达在并发/密集调用时会返回"服务暂时繁忙"
            wait = self.min_interval - (time.time() - self._last_call_at)
            if wait > 0:
                time.sleep(wait)
            self._last_call_at = time.time()

            try:
                _, data = self._post(
                    {
                        "jsonrpc": "2.0",
                        "id": 3 + attempt,
                        "method": "tools/call",
                        "params": {"name": name, "arguments": arguments or {}},
                    }
                )
            except ProviderError as exc:
                last_error = str(exc)
                if attempt < self.max_retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise

            payload = data or {}
            if "error" in payload:
                message = str((payload.get("error") or {}).get("message") or payload["error"])
                last_error = message
                if any(h in message.lower() for h in _RETRY_HINTS) and attempt < self.max_retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise ProviderError(f"MCP 工具 {name} 报错：{message}")

            result = payload.get("result") or {}
            if result.get("isError"):
                message = _error_text(result) or str(result)[:200]
                last_error = message
                if any(h in message.lower() for h in _RETRY_HINTS) and attempt < self.max_retries:
                    log.info("mcp tool %s busy, retry %d/%d", name, attempt + 1, self.max_retries)
                    time.sleep(2.0 * (attempt + 1))
                    continue
                raise ProviderError(f"MCP 工具 {name} 返回错误：{message}")

            value = _content_to_value(result)
            if isinstance(value, dict) and value.get("error"):
                message = str((value.get("error") or {}).get("message") or value["error"])
                if any(h in message.lower() for h in _RETRY_HINTS) and attempt < self.max_retries:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise ProviderError(f"MCP 工具 {name} 错误：{message}")

            return value

        raise ProviderError(f"MCP 工具 {name} 调用失败：{last_error}")
