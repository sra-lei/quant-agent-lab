"""设置：数据源与工具的查看与自检。

P0/P1 阶段是**只读 + 自检**，不改任何配置：
* 数据源：列出全部 provider、探测健康、单独测试
* 工具：按真实依赖算可用性、单个测试、批量测试

切换数据源、启停工具属于 P2，这里不提供写接口。
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.agents import tool_health

router = APIRouter(prefix="/api/settings", tags=["settings"])


# --------------------------------------------------------------- 数据源
@router.get("/providers")
def list_providers(probe: bool = Query(True, description="是否实调 health()")) -> list[dict[str, Any]]:
    return tool_health.list_providers(probe=probe)


@router.post("/providers/{name}/test")
def test_provider(name: str) -> dict[str, Any]:
    if name not in tool_health.PROVIDER_META:
        raise HTTPException(status_code=404, detail=f"未知数据源 {name}")
    result = tool_health.probe_provider(name)
    result["name"] = name
    result["configured"] = tool_health.provider_configured(name)
    return result


# --------------------------------------------------------------- 工具
@router.get("/tools")
def list_tools(probe: bool = Query(True, description="是否探测当前数据源健康")) -> dict[str, Any]:
    return tool_health.list_tools(probe_provider_health=probe)


@router.post("/tools/test-all")
def test_all_tools(
    include_costly: bool = Query(False, description="是否包含会消耗 token 的工具"),
) -> dict[str, Any]:
    return tool_health.test_all(include_costly=include_costly)


@router.post("/tools/{key}/test")
def test_tool(key: str) -> dict[str, Any]:
    return tool_health.test_tool(key)
