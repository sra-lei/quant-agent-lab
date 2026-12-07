"""工具注册表（声明层）。

Agent 编辑器里可选的工具**只能来自这里**——避免用户填一个不存在的工具名，
运行时才炸。

一个工具由两部分组成：
- 声明：本文件的 `ToolSpec`（key / 文案 / 参数 schema）
- 实现：`tool_handlers.py` 里同名的 handler

`args_schema` 直接作为 function calling 的参数定义交给模型。
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ToolSpec:
    key: str
    label: str
    description: str
    #: 参数名列表（给前端展示用）
    params: list[str] = field(default_factory=list)
    #: JSON Schema，作为 function calling 的参数定义
    args_schema: dict = field(default_factory=dict)


CATALOG: dict[str, ToolSpec] = {
    "market.quotes": ToolSpec(
        key="market.quotes",
        label="日线行情",
        description="取标的的开高低收、成交量与成交额",
        params=["code", "days"],
        args_schema={
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "股票代码，如 600519"},
                "days": {"type": "integer", "description": "回看的交易日数量", "default": 60},
            },
            "required": ["code"],
        },
    ),
    "market.fundamentals": ToolSpec(
        key="market.fundamentals",
        label="财务指标",
        description="取 PE/PB/ROE、营收与净利同比",
        params=["code", "period"],
        args_schema={
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "股票代码"},
                "period": {"type": "string", "description": "报告期，如 2026Q3"},
            },
            "required": ["code"],
        },
    ),
    "market.announcements": ToolSpec(
        key="market.announcements",
        label="公告与研报",
        description="取近 N 天公告标题、类型与日期",
        params=["code", "days"],
        args_schema={
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "股票代码"},
                "days": {"type": "integer", "description": "回看天数", "default": 90},
            },
            "required": ["code"],
        },
    ),
    "market.breadth": ToolSpec(
        key="market.breadth",
        label="市场宽度",
        description="涨跌家数、涨停跌停数、换手率",
        params=["date"],
        args_schema={
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "日期 YYYY-MM-DD，缺省为今天"},
            },
        },
    ),
    "zvt.kline": ToolSpec(
        key="zvt.kline",
        label="本地日线+缠论",
        description="从本地 zvt 全市场库取个股日线（后复权），附带缠论方向/笔/中枢状态",
        params=["code", "days"],
        args_schema={
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "股票代码，如 600519"},
                "days": {"type": "integer", "description": "回看的交易日数量", "default": 60},
            },
            "required": ["code"],
        },
    ),
    "zvt.limit_board": ToolSpec(
        key="zvt.limit_board",
        label="涨停梯队（本地库）",
        description="全市场涨停股清单与连板梯队、炸板数、封板成功率、面王、涨跌家数",
        params=["date"],
        args_schema={
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "交易日 YYYY-MM-DD，缺省为库内最新交易日"},
            },
        },
    ),
    "zvt.breadth": ToolSpec(
        key="zvt.breadth",
        label="市场宽度（本地库）",
        description="涨跌家数、涨跌停数、中位涨幅、成交额、封板成功率",
        params=["date"],
        args_schema={
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "交易日 YYYY-MM-DD，缺省为库内最新交易日"},
            },
        },
    ),
    "calc.indicators": ToolSpec(
        key="calc.indicators",
        label="技术指标",
        description="计算均线、量比、区间涨跌幅等派生指标",
        params=["code", "window"],
        args_schema={
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "股票代码"},
                "window": {"type": "integer", "description": "统计窗口（交易日）", "default": 20},
            },
            "required": ["code"],
        },
    ),
    "calc.risk": ToolSpec(
        key="calc.risk",
        label="收益与风险",
        description="区间收益、年化收益/波动、最大回撤与恢复、VaR95/ES95、Sharpe/Sortino/Calmar、最好最差单日",
        params=["code", "days", "risk_free_annual_pct"],
        args_schema={
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "股票代码"},
                "days": {"type": "integer", "description": "回看交易日数，默认 250", "default": 250},
                "risk_free_annual_pct": {"type": "number", "description": "无风险年化利率%，默认 2.0", "default": 2.0},
            },
            "required": ["code"],
        },
    ),
    "calc.beta": ToolSpec(
        key="calc.beta",
        label="Beta/相关性",
        description="个股相对基准的 beta、年化 alpha、相关系数、波动率比",
        params=["code", "benchmark", "days"],
        args_schema={
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "股票代码"},
                "benchmark": {"type": "string", "description": "基准代码（须在本地库中存在），默认 000001", "default": "000001"},
                "days": {"type": "integer", "description": "回看交易日数，默认 250", "default": 250},
            },
            "required": ["code"],
        },
    ),
    "calc.score": ToolSpec(
        key="calc.score",
        label="规则打分",
        description="按既定权重对候选做可解释打分",
        params=["pe", "roe", "growth"],
        args_schema={
            "type": "object",
            "properties": {
                "pe": {"type": "number", "description": "市盈率 TTM"},
                "roe": {"type": "number", "description": "净资产收益率（小数，0.15 表示 15%）"},
                "growth": {"type": "number", "description": "净利同比（小数）"},
            },
            "required": ["pe", "roe", "growth"],
        },
    ),
    # ---------------------------------------------------------- 复要（同花顺）
    "fuyao.limit_stats": ToolSpec(
        key="fuyao.limit_stats",
        label="涨停统计（复要）",
        description="封板率、涨停/触及涨停/炸板家数、各连板档位家数与晋级率",
        params=["date"],
        args_schema={
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "交易日 YYYY-MM-DD，缺省取最新"},
            },
        },
    ),
    "fuyao.limit_up_pool": ToolSpec(
        key="fuyao.limit_up_pool",
        label="涨停池（复要）",
        description="当日涨停股清单：涨停时间、题材原因、连板天数、封单额，可按连板数排序",
        params=["date", "size"],
        args_schema={
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "交易日 YYYY-MM-DD，缺省取最新"},
                "size": {"type": "integer", "description": "返回条数，最大 200", "default": 50},
            },
        },
    ),
    "fuyao.limit_down_pool": ToolSpec(
        key="fuyao.limit_down_pool",
        label="跌停池（复要）",
        description="当日跌停股清单与炸板股清单，含换手率与封单",
        params=["date", "size"],
        args_schema={
            "type": "object",
            "properties": {
                "date": {"type": "string", "description": "交易日 YYYY-MM-DD，缺省取最新"},
                "size": {"type": "integer", "description": "返回条数，最大 200", "default": 50},
            },
        },
    ),
    "fuyao.ladder": ToolSpec(
        key="fuyao.ladder",
        label="连板天梯（复要）",
        description="近 30 个交易日的连板梯队矩阵，用于判断情绪周期位置",
        params=[],
        args_schema={"type": "object", "properties": {}},
    ),
    "fuyao.index_quotes": ToolSpec(
        key="fuyao.index_quotes",
        label="指数行情（复要）",
        description="沪深300、中证500、上证指数等宽基指数的现价与涨跌幅",
        params=["codes"],
        args_schema={
            "type": "object",
            "properties": {
                "codes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "指数代码，如 000300.SH；留空取沪深300/中证500/上证指数",
                },
            },
        },
    ),
    "fuyao.hot_stocks": ToolSpec(
        key="fuyao.hot_stocks",
        label="热股榜（复要）",
        description="同花顺人气热股榜，含排名与名次变化",
        params=["period", "limit"],
        args_schema={
            "type": "object",
            "properties": {
                "period": {"type": "string", "enum": ["day", "hour"], "description": "榜单周期", "default": "day"},
                "limit": {"type": "integer", "description": "条数，最大 100", "default": 30},
            },
        },
    ),
    "fuyao.dragon_tiger": ToolSpec(
        key="fuyao.dragon_tiger",
        label="龙虎榜（复要）",
        description="当日龙虎榜个股与席位，可按全部/机构/游资筛选",
        params=["board_type", "size"],
        args_schema={
            "type": "object",
            "properties": {
                "board_type": {"type": "string", "enum": ["all", "institution", "hot_money"],
                                "description": "榜单类型", "default": "all"},
                "size": {"type": "integer", "description": "返回条数", "default": 50},
            },
        },
    ),
    "llm.complete": ToolSpec(
        key="llm.complete",
        label="模型生成",
        description="把素材交给大模型生成判断或文字结论",
        params=["prompt"],
        args_schema={
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "要交给模型的具体问题"},
            },
            "required": ["prompt"],
        },
    ),
    "report.write": ToolSpec(
        key="report.write",
        label="报告写入",
        description="把结构化结论写成 Markdown 报告文件",
        params=["title", "body"],
        args_schema={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "报告标题"},
                "body": {"type": "string", "description": "Markdown 正文"},
            },
            "required": ["title", "body"],
        },
    ),
}


def all_tools() -> list[dict]:
    return [
        {
            "key": t.key,
            "label": t.label,
            "description": t.description,
            "params": t.params,
            "args_schema": t.args_schema,
        }
        for t in CATALOG.values()
    ]


def validate_tools(keys: list[str]) -> list[str]:
    """返回未知工具名（空列表表示全部合法）。"""
    return [k for k in keys if k not in CATALOG]


# ------------------------------------------------------------------ 依赖与自检
#: 每个工具**真实**依赖的资源。取值：
#:   'provider'   需要当前数据源在线（market.* 与 calc.indicators）
#:   'zvt_local'  需要本地 ~/zvt-home 的 zvt 库可读
#:   'llm'        需要真实 LLM（mock 模式下不可用）
#:   'filesystem' 需要可写 reports/ 目录
#:   None         纯计算，恒可用
#:
#: ⚠️ calc.indicators 名字看起来是纯计算，实现里却要调 provider.quotes 拉行情，
#:    依赖是 provider —— 这是最容易误判的一条，改依赖前先看 handler。
TOOL_REQUIRES: dict[str, str | None] = {
    "market.quotes": "local_quotes",
    "market.fundamentals": "provider",
    "market.announcements": "provider",
    "market.breadth": "provider",
    "calc.indicators": "provider",
    "calc.risk": "zvt_local",
    "calc.beta": "zvt_local",
    "calc.score": None,
    "llm.complete": "llm",
    "report.write": "filesystem",
    "zvt.kline": "zvt_local",
    "zvt.limit_board": "zvt_local",
    "zvt.breadth": "zvt_local",
    # 复要数据源：需要 FUYAO_API_KEY，与当前选中的 provider 无关
    "fuyao.limit_stats": "fuyao",
    "fuyao.limit_up_pool": "fuyao",
    "fuyao.limit_down_pool": "fuyao",
    "fuyao.ladder": "fuyao",
    "fuyao.hot_stocks": "fuyao",
    "fuyao.index_quotes": "fuyao",
    "fuyao.dragon_tiger": "fuyao",
}

#: 自检用的样例参数。必须是最小成本、能稳定跑通的组合。
TOOL_SAMPLE_ARGS: dict[str, dict] = {
    "market.quotes": {"code": "600519", "days": 5},
    "market.fundamentals": {"code": "600519", "period": "2026Q3"},
    "market.announcements": {"code": "600519", "days": 30},
    "market.breadth": {},
    "calc.indicators": {"code": "600519", "window": 20},
    "calc.score": {"pe": 21.67, "roe": 0.2377, "growth": 0.12},
    "llm.complete": {"prompt": "只回复两个字：正常"},
    "report.write": {"title": "工具自检", "body": "这是一条工具自检记录。"},
    "zvt.kline": {"code": "600519", "days": 10},
    "zvt.limit_board": {},
    "zvt.breadth": {},
    "fuyao.limit_stats": {},
    "fuyao.limit_up_pool": {"size": 5},
    "fuyao.limit_down_pool": {"size": 5},
    "fuyao.ladder": {},
    "fuyao.hot_stocks": {"limit": 5},
    "fuyao.index_quotes": {},
    "fuyao.dragon_tiger": {"size": 5},
}

#: 需要花钱/耗时的工具，批量测试时默认跳过
TOOL_COSTLY = {"llm.complete"}


def openai_tools(keys: list[str]) -> list[dict]:
    """把选中的工具转成 OpenAI function calling 的 tools 参数。"""
    out: list[dict] = []
    for key in keys:
        spec = CATALOG.get(key)
        if spec is None:
            continue
        out.append(
            {
                "type": "function",
                "function": {
                    "name": key.replace(".", "__"),
                    "description": f"{spec.label}：{spec.description}",
                    "parameters": spec.args_schema or {"type": "object", "properties": {}},
                },
            }
        )
    return out


def key_from_function_name(name: str) -> str:
    """function name 不能带点，映射回来。"""
    return name.replace("__", ".")


OUTPUT_FORMATS: list[dict] = [
    {
        "type": "json_schema",
        "label": "JSON Schema（结构化）",
        "description": "输出必须通过给定 JSON Schema 校验，适合下游程序消费",
    },
    {
        "type": "markdown_table",
        "label": "Markdown 表格",
        "description": "输出为可读表格，适合直接展示",
    },
    {
        "type": "text",
        "label": "纯文本",
        "description": "自由文本结论，不做结构约束",
    },
]

DEFAULT_OUTPUT_SCHEMA: dict = {
    "type": "object",
    "required": ["candidates"],
    "properties": {
        "candidates": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["code", "stance", "conviction", "rationale"],
                "properties": {
                    "code": {"type": "string"},
                    "stance": {"type": "string", "enum": ["long", "watch", "avoid"]},
                    "conviction": {"type": "number", "minimum": 0, "maximum": 1},
                    "rationale": {"type": "string"},
                },
            },
        },
        "notes": {"type": "string"},
    },
}
