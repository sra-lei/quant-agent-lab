"""Runtime configuration.

All settings come from environment variables so the same image can be deployed
to a laptop, a cloud VM, or CI without code changes.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# 加载 backend/.env（仓库根目录的 .env 作为兜底）。
# 没装 python-dotenv 时静默跳过：环境变量仍然可用，不阻塞启动。
try:
    from dotenv import load_dotenv

    _here = Path(__file__).resolve()
    for _candidate in (_here.parents[1] / ".env", _here.parents[2] / ".env"):
        if _candidate.is_file():
            load_dotenv(_candidate, override=False)
            break
except Exception:  # noqa: BLE001
    pass


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    return int(raw) if raw.isdigit() else default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name).lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    # --- storage -----------------------------------------------------------
    # 默认落在 backend/quant_agent_lab.db（绝对路径）：用相对路径时，
    # uvicorn 的工作目录一变（仓库根 vs backend/）就会各自建一个库，数据看起来"消失"。
    database_url: str = field(
        default_factory=lambda: _env(
            "DATABASE_URL",
            f"sqlite:///{Path(__file__).resolve().parents[1] / 'quant_agent_lab.db'}",
        )
    )

    # --- orchestration -----------------------------------------------------
    # "simple" (built-in state machine) or "langgraph" (optional dependency)
    orchestrator: str = field(default_factory=lambda: _env("ORCHESTRATOR", "simple"))

    # --- 复要（同花顺数据） ------------------------------------------------
    fuyao_api_key: str = field(default_factory=lambda: _env("FUYAO_API_KEY"))
    fuyao_base_url: str = field(
        default_factory=lambda: _env("FUYAO_BASE_URL", "https://fuyao.aicubes.cn")
    )

    # --- data providers ----------------------------------------------------
    data_provider: str = field(default_factory=lambda: _env("DATA_PROVIDER", "mock"))
    #: 持仓成本是否把买入手续费计入。true=摊薄成本（券商常见）；false=成交均价
    position_cost_includes_fee: bool = field(
        default_factory=lambda: _env("POSITION_COST_INCLUDES_FEE", "true").lower() in ("1", "true", "yes")
    )
    tdx_mcp_endpoint: str = field(default_factory=lambda: _env("TDX_MCP_ENDPOINT"))
    tdx_mcp_token: str = field(default_factory=lambda: _env("TDX_MCP_TOKEN"))
    #: 通达信 TQLEX 结构化 HTTP API（与 MCP 端点不是同一个东西）
    tdx_tqlex_endpoint: str = field(
        default_factory=lambda: _env("TDX_TQLEX_ENDPOINT", "http://tdxhub.icfqs.com:7615/TQLEX")
    )
    wind_mcp_endpoint: str = field(default_factory=lambda: _env("WIND_MCP_ENDPOINT"))
    wind_mcp_token: str = field(default_factory=lambda: _env("WIND_MCP_TOKEN"))

    # --- llm ---------------------------------------------------------------
    llm_provider: str = field(default_factory=lambda: _env("LLM_PROVIDER", "mock"))
    llm_model_cheap: str = field(
        default_factory=lambda: _env("LLM_MODEL_CHEAP", "deepseek-v4-flash")
    )
    llm_model_strong: str = field(
        default_factory=lambda: _env("LLM_MODEL_STRONG", "deepseek-v4-flash")
    )
    llm_api_key: str = field(default_factory=lambda: _env("LLM_API_KEY"))
    llm_base_url: str = field(
        default_factory=lambda: _env("LLM_BASE_URL", "https://api.deepseek.com/v1")
    )

    # --- guard rails -------------------------------------------------------
    max_tokens_per_run: int = field(default_factory=lambda: _env_int("MAX_TOKENS_PER_RUN", 120_000))
    max_universe: int = field(default_factory=lambda: _env_int("MAX_UNIVERSE", 50))
    demo_mode: bool = field(default_factory=lambda: _env_bool("DEMO_MODE", True))

    # --- misc --------------------------------------------------------------
    api_cors_origins: str = field(default_factory=lambda: _env("API_CORS_ORIGINS", "*"))

    @property
    def cors_origins(self) -> list[str]:
        raw = self.api_cors_origins
        return ["*"] if raw.strip() == "*" else [o.strip() for o in raw.split(",") if o.strip()]


settings = Settings()
