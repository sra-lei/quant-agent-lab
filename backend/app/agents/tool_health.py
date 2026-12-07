"""工具健康度：依赖判定 + 实调自检。

这个模块回答两个问题：
1. **这个工具现在能不能用？** —— 按 `TOOL_REQUIRES` 检查它依赖的资源
2. **它到底能不能跑通？** —— 用 `TOOL_SAMPLE_ARGS` 真调一次，看返回里有没有 error

设计约束：
* 一律**实调**，不读缓存也不假装成功；`llm.complete` 会花 token，默认不进批量测试
* 依赖健康统一通过 provider 的 `health()` 获取，不猜配置（配置了但连不上 ≠ 可用）
* 任何异常都转成 `{ok: False, detail}`，不让设置页因为一个坏数据源整个 500
"""

from __future__ import annotations

import json
import os
import time
from datetime import date
from pathlib import Path
from typing import Any

from app.agents.tool_handlers import ToolContext, execute_tool
from app.agents.tools import CATALOG, TOOL_COSTLY, TOOL_REQUIRES, TOOL_SAMPLE_ARGS
from app.config import settings
from app.data import registry
from app.repo.zvt_local import DEFAULT_DATA_DIR

#: 数据源的展示信息与已知限制（限制来自各适配器实现的硬边界，不要凭印象写）
PROVIDER_META: dict[str, dict[str, str]] = {
    "mock": {
        "label": "模拟数据",
        "description": "内存假数据，零依赖，用于演示与自检",
        "limits": "无真实行情，不可用于投研结论",
    },
    "tdx_wenda": {
        "label": "通达信 · 问小达",
        "description": "自然语言取数，覆盖面广",
        "limits": "单次最多 20 个交易日；不提供公告",
    },
    "tdx_tqlex": {
        "label": "通达信 · TQLEX",
        "description": "结构化 HTTP 接口，按 Entry 路由，返回 JSON",
        "limits": "无公告、无市场宽度；TQFlag 复权参数不生效（恒不复权）",
    },
    "fuyao": {
        "label": "复要 · 同花顺数据",
        "description": "行情、涨跌停池与统计、连板天梯、热股榜、龙虎榜、交易日历",
        "limits": "无公告；资金流/指数资金流/成交额预测返回 2004（仅同花顺 AI 客户端可用）",
    },
    "wind_mcp": {
        "label": "Wind MCP",
        "description": "Wind 数据，提供行情与基本面",
        "limits": "需 Windows 本机 WindPy；不提供公告",
    },
}

#: 依赖项的展示名
DEPENDENCY_LABEL = {
    "provider": "数据源",
    "zvt_local": "本地 zvt 库",
    "llm": "大模型",
    "filesystem": "文件系统",
    "fuyao": "复要数据源",
}


# --------------------------------------------------------------- provider
def provider_configured(name: str) -> bool:
    """是否具备最基本的配置（不代表连得上）。"""
    if name == "mock":
        return True
    if name == "tdx_wenda":
        return bool(settings.tdx_mcp_endpoint)
    if name == "tdx_tqlex":
        return bool(settings.tdx_mcp_token)   # TQLEX 端点有默认值，只需 token
    if name == "wind_mcp":
        return bool(settings.wind_mcp_endpoint)
    if name == "fuyao":
        return bool(settings.fuyao_api_key)
    return False


def probe_provider(name: str) -> dict[str, Any]:
    """实调 provider.health()，返回 ok/detail/耗时。"""
    started = time.perf_counter()
    try:
        provider = registry.get_provider(name)
        health = provider.health()
        ok, detail = bool(health.ok), health.detail
    except Exception as exc:  # noqa: BLE001 - 坏数据源不该让页面 500
        ok, detail = False, "%s: %s" % (type(exc).__name__, exc)
    return {
        "ok": ok,
        "detail": detail,
        "latency_ms": round((time.perf_counter() - started) * 1000),
    }


def list_providers(probe: bool = True) -> list[dict[str, Any]]:
    active = settings.data_provider
    out: list[dict[str, Any]] = []
    for name in registry.available_providers():
        meta = PROVIDER_META.get(name, {})
        item: dict[str, Any] = {
            "name": name,
            "label": meta.get("label", name),
            "description": meta.get("description", ""),
            "limits": meta.get("limits", ""),
            "configured": provider_configured(name),
            "active": name == active,
            "ok": None,
            "detail": "",
            "latency_ms": None,
        }
        if probe and item["configured"]:
            item.update(probe_provider(name))
        elif not item["configured"]:
            item["detail"] = "未配置连接参数"
        out.append(item)
    return out


# --------------------------------------------------------------- 依赖状态
def _zvt_state() -> dict[str, Any]:
    root = Path(os.path.expanduser(os.environ.get("ZVT_DATA_DIR") or DEFAULT_DATA_DIR))
    kdata = root / "em" / "em_stock_1d_hfq_kdata.db"
    if not kdata.exists():
        return {"ok": False, "detail": "本地日线库不存在：%s" % kdata}
    size_mb = kdata.stat().st_size / 1024 / 1024
    return {"ok": True, "detail": "本地库 %.0f MB" % size_mb}


def _llm_state() -> dict[str, Any]:
    from app.core.llm import get_llm

    try:
        llm = get_llm(tier="cheap")
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "detail": "%s: %s" % (type(exc).__name__, exc)}
    if type(llm).__name__ == "MockLLM":
        return {"ok": False, "detail": "当前是 MockLLM（未配置 LLM_API_KEY 或 LLM_PROVIDER=mock）"}
    return {"ok": True, "detail": "模型 %s" % getattr(llm, "model", "unknown")}


def _fs_state() -> dict[str, Any]:
    target = Path("reports")
    try:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        return {"ok": False, "detail": "reports/ 不可写：%s" % exc}
    return {"ok": True, "detail": "reports/ 可写"}


def _local_quotes_state(provider_state: dict[str, Any]) -> dict[str, Any]:
    """本地日线库是否可用；不可用时明确说明会回退到当前数据源。"""
    import os

    path = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")
    if os.path.exists(path):
        size_mb = round(os.path.getsize(path) / 1e6)
        return {"ok": True, "detail": "本地不复权日线库 %s MB（缺失时回退 %s）"
                                      % (size_mb, settings.data_provider)}
    return {"ok": provider_state["ok"],
            "detail": "本地日线库不存在，回退 %s：%s" % (settings.data_provider, provider_state["detail"])}


def dependency_state(probe_provider_health: bool = True) -> dict[str, dict[str, Any]]:
    """四类依赖的当前状态。"""
    active = settings.data_provider
    if not provider_configured(active):
        provider_state = {"ok": False, "detail": "当前数据源 %s 未配置" % active}
    elif probe_provider_health:
        probe = probe_provider(active)
        provider_state = {"ok": probe["ok"], "detail": "%-10s %s" % (active, probe["detail"])}
    else:
        provider_state = {"ok": True, "detail": "%s（未探测）" % active}

    # 复要是独立于「当前 provider」的第二数据源，单独探测
    if not settings.fuyao_api_key:
        fuyao_state = {"ok": False, "detail": "未配置 FUYAO_API_KEY"}
    elif probe_provider_health:
        probe = probe_provider("fuyao")
        fuyao_state = {"ok": probe["ok"], "detail": probe["detail"]}
    else:
        fuyao_state = {"ok": True, "detail": "fuyao（未探测）"}

    # 行情已改为「本地不复权日线优先」，价格是真实价而非后复权，缺失时才回退 provider
    local_state = _local_quotes_state(provider_state)

    return {
        "provider": provider_state,
        "local_quotes": local_state,
        "zvt_local": _zvt_state(),
        "llm": _llm_state(),
        "filesystem": _fs_state(),
        "fuyao": fuyao_state,
    }


# --------------------------------------------------------------- 工具清单
def _requires_label(required: str | None, deps: dict[str, dict[str, Any]]) -> str:
    """把依赖写成具体名称，而不是笼统的「数据源」。

    用户需要一眼看出这个工具到底吃哪条管道（tdx_wenda / tdx_tqlex / 本地库 …），
    只写「数据源」等于没说。
    """
    if required is None:
        return "无"
    if required == "local_quotes":
        return "本地日线优先（缺失回退 %s）" % settings.data_provider
    if required == "provider":
        return "数据源（%s）" % settings.data_provider
    if required == "zvt_local":
        return "本地库（zvt-home）"
    if required == "llm":
        detail = str(deps.get("llm", {}).get("detail") or "")
        model = detail[len("模型 "):] if detail.startswith("模型 ") else "未配置"
        return "大模型（%s）" % model
    if required == "filesystem":
        return "本地磁盘（reports/）"
    if required == "fuyao":
        return "数据源（复要·同花顺）"
    return DEPENDENCY_LABEL.get(required, required)


def list_tools(probe_provider_health: bool = True) -> dict[str, Any]:
    deps = dependency_state(probe_provider_health)
    items: list[dict[str, Any]] = []

    for key, spec in CATALOG.items():
        required = TOOL_REQUIRES.get(key)
        if required is None:
            status, reason = "ok", "纯计算，无外部依赖"
        else:
            dep = deps.get(required, {"ok": False, "detail": "未知依赖"})
            status = "ok" if dep["ok"] else "blocked"
            reason = dep["detail"]

        items.append(
            {
                "key": key,
                "label": spec.label,
                "description": spec.description,
                "params": spec.params,
                "requires": required,
                "requires_label": _requires_label(required, deps),
                "status": status,
                "reason": reason,
                "costly": key in TOOL_COSTLY,
                "sample_args": TOOL_SAMPLE_ARGS.get(key, {}),
            }
        )

    return {
        "items": items,
        "total": len(items),
        "ok_count": sum(1 for i in items if i["status"] == "ok"),
        "dependencies": deps,
    }


# --------------------------------------------------------------- 工具自检
def test_tool(key: str) -> dict[str, Any]:
    """用样例参数真调一次，返回是否通过、耗时与结果预览。"""
    if key not in CATALOG:
        return {"key": key, "ok": False, "error": "未知工具", "latency_ms": 0, "preview": ""}

    args = TOOL_SAMPLE_ARGS.get(key, {})
    ctx = ToolContext(provider=registry.get_provider(), as_of=date.today())
    started = time.perf_counter()
    try:
        result = execute_tool(ctx, key, args)
    except Exception as exc:  # noqa: BLE001 - execute_tool 本应自己兜住，这里再兜一层
        return {
            "key": key,
            "ok": False,
            "error": "%s: %s" % (type(exc).__name__, exc),
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "preview": "",
        }

    latency = round((time.perf_counter() - started) * 1000)
    error = result.get("error") if isinstance(result, dict) else None
    try:
        preview = json.dumps(result, ensure_ascii=False, default=str)
    except Exception:  # noqa: BLE001
        preview = str(result)
    return {
        "key": key,
        "ok": error is None,
        "error": error,
        "latency_ms": latency,
        "preview": preview[:400],
        "sample_args": args,
    }


def test_all(include_costly: bool = False) -> dict[str, Any]:
    """串行跑一遍（2C2G 不并发打接口），默认跳过花钱的工具。"""
    results: list[dict[str, Any]] = []
    skipped: list[str] = []
    started = time.perf_counter()

    for key in CATALOG:
        if key in TOOL_COSTLY and not include_costly:
            skipped.append(key)
            continue
        results.append(test_tool(key))

    passed = sum(1 for r in results if r["ok"])
    return {
        "results": results,
        "passed": passed,
        "failed": [r["key"] for r in results if not r["ok"]],
        "skipped": skipped,
        "total": len(results),
        "total_ms": round((time.perf_counter() - started) * 1000),
    }
