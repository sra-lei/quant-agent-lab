"""总览大屏聚合接口。

设计见 `docs/09-总览大屏设计.md`。

**当前阶段是 P0 占位**：六块数据全部是 mock，但契约按最终形态定死。
这样前端可以一次写完，后续接真实数据只改 provider，不改组件。

约定：每个模块都带 `status / source / as_of`，
前端据此渲染"未接入"占位，而不是把空数据画成 0——
"没有资金流入"和"不知道有没有资金流入"是两回事。
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Query

from app.repo import market

router = APIRouter(prefix="/api/dashboard")

#: 与真实 2026-11-12 的盘面对齐，方便评审时对照
AS_OF = "2026-11-12"


def _sentiment_series(days: int = 60) -> list[dict[str, Any]]:
    """确定性的情绪指数序列（mock）。不用随机数，保证每次刷新一致。"""
    start = date(2026, 11, 12) - timedelta(days=days * 7 // 5 + 10)
    out: list[dict[str, Any]] = []
    for i in range(days):
        # 主干：一段上行后回落，叠加两层波动
        base = 55 + 18 * math.sin(i / 9.0) - 0.22 * i
        wave = 6 * math.sin(i / 2.3) + 3 * math.sin(i / 1.1)
        value = max(8.0, min(96.0, base + wave))
        day = start + timedelta(days=int(i * 1.4))
        out.append({"date": day.isoformat(), "value": round(value, 1)})
    out[-3]["value"] = 63.2
    out[-2]["value"] = 58.1
    out[-1] = {"date": AS_OF, "value": 42.6}
    return out


def _conflict_text(s: dict[str, Any]) -> str:
    t = s["today"]
    ratio = t["up"] / max(t["n"], 1)
    if ratio <= 0.2 and t["lu"] >= 20:
        return f"全市场普跌，但仍有 {t['lu']} 家涨停——恐慌中没有出现全面溃散"
    if ratio >= 0.8:
        return f"全市场普涨（涨 {t['up']} / 跌 {t['down']}），跌停仅 {t['ld']} 家"
    if t["med"] < 0:
        return f"涨跌分化偏弱，中位 {t['med']:+.2f}%，上涨 {t['up']} 家"
    return f"涨跌分化偏强，中位 {t['med']:+.2f}%，上涨 {t['up']} 家"


def _panorama() -> dict[str, Any]:
    """全景态势：由本地行情库实时计算，不再使用 mock。"""
    try:
        s = market.snapshot()
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "degraded",
            "source": "本地库（em_stock_1d_kdata）",
            "as_of": AS_OF,
            "note": f"行情库读取失败：{type(exc).__name__}: {exc}",
            "data": None,
        }
    t = s["today"]
    return {
        "status": "ok",
        "source": "本地库 em_stock_1d_kdata（实时计算）",
        "as_of": s["as_of_date"],
        "note": "情绪指数为本地合成口径，非外部指数",
        "data": {
            "brief": s["brief"],
            "phase": s["phase"],
            "sentiment_index": {
                "today": t["idx"],
                "yesterday": t["prev_idx"],
                "delta": t["delta"],
                "trend_5d": s["trend_5d"],
            },
            "core_conflict": {"text": _conflict_text(s), "evidences": s["evidences"]},
        },
    }


def _capital_flow() -> dict[str, Any]:
    return {
        "status": "degraded",
        "source": "mock（待接 akshare:board_fund_flow）",
        "as_of": f"{AS_OF} 15:35",
        "note": "板块资金流接口未接入，数据为示例",
        "data": {
            "net_inflow_top": [
                {"board": "光伏设备", "net_inflow_yi": 38.4, "change_pct": 2.31, "leader": "亚玛顿"},
                {"board": "银行", "net_inflow_yi": 21.7, "change_pct": 0.84, "leader": "招商银行"},
                {"board": "食品饮料", "net_inflow_yi": 12.5, "change_pct": 0.41, "leader": "贵州茅台"},
                {"board": "公用事业", "net_inflow_yi": 8.9, "change_pct": 0.62, "leader": "东方环宇"},
                {"board": "家用电器", "net_inflow_yi": 6.3, "change_pct": 0.35, "leader": "日出东方"},
            ],
            "net_outflow_top": [
                {"board": "半导体", "net_outflow_yi": 46.2, "change_pct": -2.14, "leader": "中芯国际"},
                {"board": "电力设备", "net_outflow_yi": 31.8, "change_pct": -1.86, "leader": "宁德时代"},
                {"board": "医药生物", "net_outflow_yi": 24.1, "change_pct": -1.42, "leader": "药明康德"},
                {"board": "计算机", "net_outflow_yi": 19.6, "change_pct": -2.31, "leader": "科大讯飞"},
                {"board": "有色金属", "net_outflow_yi": 14.2, "change_pct": -1.07, "leader": "北方稀土"},
            ],
            "note": "净额以主力资金计，不含散户小单",
        },
    }


def _sentiment() -> dict[str, Any]:
    """情绪脉搏：连续 60 个交易日的情绪指数序列 + 当日极端标的。"""
    try:
        s = market.snapshot()
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "degraded",
            "source": "本地库（em_stock_1d_kdata）",
            "as_of": AS_OF,
            "note": f"行情库读取失败：{type(exc).__name__}: {exc}",
            "data": None,
        }
    return {
        "status": "ok",
        "source": "本地库 em_stock_1d_kdata（实时计算）",
        "as_of": s["as_of_date"],
        "note": "指数由涨跌家数、中位涨幅、涨跌停家数合成；连板数按涨跌幅阈值判定",
        "data": {"series": s["series"], "ma20": s["ma20"], "extremes": s["extremes"]},
    }


def _opportunity() -> dict[str, Any]:
    return {
        "status": "degraded",
        "source": "mock（板块维度待接）",
        "as_of": AS_OF,
        "note": "板块热度数据未接入，雷达值为示例",
        "data": {
            "axes": ["题材热度", "资金强度", "赚钱效应", "持续性", "拥挤度"],
            "today": [72, 41, 38, 55, 66],
            "ma5": [65, 58, 62, 60, 48],
            "picks": [
                {"direction": "低位首板确认", "conviction": 0.72, "reason": "高位断层，资金转向低位补涨"},
                {"direction": "光伏设备", "conviction": 0.61, "reason": "净流入连续 3 日居前"},
                {"direction": "回避高位 4 板以上", "conviction": 0.68, "reason": "高位股次日平均 -6.2%"},
            ],
        },
    }


def _risks() -> dict[str, Any]:
    return {
        "status": "degraded",
        "source": "mock（规则引擎待写）",
        "as_of": f"{AS_OF} 15:35",
        "note": "预警条目为示例，规则引擎尚未实现",
        "data": {
            "items": [
                {
                    "level": "high",
                    "title": "高位股进入亏钱效应",
                    "evidence": "5 板以上个股次日平均 -6.2%，连续 2 日",
                    "source": "规则:连板断层",
                    "time": f"{AS_OF} 15:05",
                },
                {
                    "level": "high",
                    "title": "封板率跌破 50%",
                    "evidence": "37 涨停 / 42 炸板 = 46.8%",
                    "source": "zvt",
                    "time": f"{AS_OF} 15:05",
                },
                {
                    "level": "medium",
                    "title": "涨停家数单日腰斩",
                    "evidence": "82 → 37，跌幅 55%",
                    "source": "zvt",
                    "time": f"{AS_OF} 15:05",
                },
                {
                    "level": "medium",
                    "title": "指数缩量下跌",
                    "evidence": "成交额 1.60 万亿，较前日 -11.3%",
                    "source": "zvt",
                    "time": f"{AS_OF} 15:05",
                },
                {
                    "level": "low",
                    "title": "面王回撤 17.56%",
                    "evidence": "华阳智能 301502 冲高回落",
                    "source": "zvt",
                    "time": f"{AS_OF} 15:02",
                },
            ]
        },
    }


def _portfolio() -> dict[str, Any]:
    return {
        "status": "degraded",
        "source": "mock（手工占位，未接真实账户）",
        "as_of": f"{AS_OF} 15:35",
        "note": "持仓为示例数据，可在设置中导入后再看真实盈亏",
        "data": {
            "summary": {
                "total_pnl": 8420.5,
                "total_pnl_pct": 4.21,
                "today_pnl": -1230.0,
                "match_score": 62,
            },
            "positions": [
                {"code": "600519", "name": "贵州茅台", "cost": 1350.0, "price": 1410.27, "pnl_pct": 4.46, "weight": 32, "hot_board": "食品饮料"},
                {"code": "002623", "name": "亚玛顿", "cost": 28.4, "price": 31.18, "pnl_pct": 9.79, "weight": 26, "hot_board": "光伏设备"},
                {"code": "000858", "name": "五粮液", "cost": 148.0, "price": 139.5, "pnl_pct": -5.74, "weight": 24, "hot_board": "食品饮料"},
                {"code": "600036", "name": "招商银行", "cost": 39.2, "price": 41.6, "pnl_pct": 6.12, "weight": 18, "hot_board": "银行"},
            ],
            "advices": [
                {"code": "002623", "action": "reduce", "reason": "已 4 连板且光伏居净流入首位，兑现一半", "trigger": "明日冲高不封板即减"},
                {"code": "600519", "action": "hold", "reason": "板块不在流入前列，但成本低，不主动加仓", "trigger": "跌破 1350 减半"},
                {"code": "000858", "action": "watch", "reason": "亏损中，等待板块资金回流再补", "trigger": "食品饮料进入净流入前三"},
                {"code": "600036", "action": "hold", "reason": "防御属性，指数弱时抗跌", "trigger": "跌破 39.2 止损"},
            ],
        },
    }


@router.get("")
def dashboard(date_: str | None = Query(default=None, alias="date")) -> dict[str, Any]:
    modules = {
        "panorama": _panorama(),
        "capital_flow": _capital_flow(),
        "sentiment": _sentiment(),
        "opportunity": _opportunity(),
        "risks": _risks(),
        "portfolio": _portfolio(),
    }
    degraded = [k for k, v in modules.items() if v["status"] != "ok"]
    as_of = date_ or next(
        (m["as_of"] for m in modules.values() if m.get("status") == "ok" and m.get("as_of")), AS_OF
    )
    return {
        "as_of": as_of,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mock": len(degraded) == len(modules),
        "degraded_modules": degraded,
        "modules": modules,
    }
