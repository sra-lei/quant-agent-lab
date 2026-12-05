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

from app.db.models import Position
from app.db.session import session_scope
from app.repo import market
from app.repo import positions as positions_repo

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
    """机会雷达：五个维度与行业推荐全部由行情库计算。"""
    try:
        s = market.snapshot()
        opp = s.get("opportunity") or {}
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "degraded",
            "source": "本地库（em_stock_1d_kdata + 申万行业）",
            "as_of": AS_OF,
            "note": f"行情库读取失败：{type(exc).__name__}: {exc}",
            "data": None,
        }

    if not opp.get("axes"):
        return {
            "status": "degraded",
            "source": "本地库（em_stock_1d_kdata + 申万行业）",
            "as_of": s.get("as_of_date", AS_OF),
            "note": f"行业聚合失败：{opp.get('error') or '数据不足'}",
            "data": None,
        }

    return {
        "status": "ok",
        "source": "本地库（行情 + 申万一级行业 31 个）",
        "as_of": s["as_of_date"],
        "note": "资金强度用成交额代理（无资金流数据）；推荐按涨停家数优先排序",
        "data": {
            "axes": ["题材热度", "量能强度", "赚钱效应", "持续性", "拥挤度"],
            "today": opp["axes"],
            "ma5": opp["axes_ma5"],
            "picks": opp["picks"],
        },
    }


def _risks() -> dict[str, Any]:
    """风险预警：全部由本地行情库 + 持仓实时计算，没有命中就返回空列表。"""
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
    detail = (s.get("opportunity") or {}).get("detail") or {}
    stamp = f"{s['as_of_date']} 15:00"
    items: list[dict[str, Any]] = []

    if t["med"] <= -2:
        items.append({
            "level": "high",
            "title": "全市场普跌",
            "evidence": f"中位涨跌幅 {t['med']:+.2f}%，上涨 {t['up']} / 下跌 {t['down']}（共 {t['n']} 只）",
            "source": "规则:市场宽度",
            "time": stamp,
        })

    if t["prev_lu"] >= 20 and t["lu"] < t["prev_lu"] * 0.5:
        items.append({
            "level": "high",
            "title": "涨停家数腰斩",
            "evidence": f"{t['prev_lu']} → {t['lu']} 家，降幅 {(1 - t['lu'] / t['prev_lu']) * 100:.0f}%",
            "source": "规则:情绪退潮",
            "time": stamp,
        })

    if t["ld"] >= 50:
        items.append({
            "level": "medium",
            "title": "跌停家数偏高",
            "evidence": f"今日跌停 {t['ld']} 家，涨停仅 {t['lu']} 家",
            "source": "规则:恐慌程度",
            "time": stamp,
        })

    promote = detail.get("promote")
    if promote is not None and promote <= -3:
        items.append({
            "level": "medium",
            "title": "涨停股次日亏钱效应",
            "evidence": f"昨日涨停股今日平均 {promote:+.2f}%，接力无溢价",
            "source": "规则:赚钱效应",
            "time": stamp,
        })

    if t["idx"] <= 20 and t["delta"] < 0:
        items.append({
            "level": "medium",
            "title": "情绪指数进入冰点",
            "evidence": f"情绪指数 {t['idx']:.1f}（前日 {t['prev_idx']:.1f}），处于冰点且继续下行",
            "source": "规则:情绪指数",
            "time": stamp,
        })

    # ---- 持仓相关 ----
    try:
        with session_scope() as db:
            rows = db.query(Position).filter(Position.status == "holding").all()
            holdings = [
                {"stock_code": r.stock_code, "stock_name": r.stock_name,
                 "avg_cost": float(r.avg_cost or 0), "quantity": int(r.quantity or 0),
                 "stop_loss": r.stop_loss, "note": r.note or ""}
                for r in rows
            ]
    except Exception:  # noqa: BLE001
        holdings = []

    if holdings:
        quotes = positions_repo.prices([h["stock_code"] for h in holdings])
        enriched = [positions_repo.enrich(h, quotes.get(h["stock_code"])) for h in holdings]
        total_value = sum(e["market_value"] or 0 for e in enriched) or 1

        for e in enriched:
            name = e["stock_name"] or e["stock_code"]
            if e["stop_loss"] and e["price"] is not None and e["price"] <= float(e["stop_loss"]):
                items.append({
                    "level": "high",
                    "title": f"{name} 跌破止损",
                    "evidence": f"现价 {e['price']:.3f} ≤ 止损 {float(e['stop_loss']):.3f}，浮亏 {e['pnl_pct']:+.2f}%",
                    "source": "规则:持仓止损",
                    "time": stamp,
                })
            elif e["to_stop_pct"] is not None and e["to_stop_pct"] < 3:
                items.append({
                    "level": "medium",
                    "title": f"{name} 接近止损",
                    "evidence": f"现价 {e['price']:.3f}，距止损 {float(e['stop_loss']):.3f} 仅 {e['to_stop_pct']:.2f}%",
                    "source": "规则:持仓止损",
                    "time": stamp,
                })

        for e in enriched:
            weight = (e["market_value"] or 0) / total_value * 100
            if weight >= 50:
                items.append({
                    "level": "low",
                    "title": "持仓集中度过高",
                    "evidence": f"{e['stock_name'] or e['stock_code']} 占持仓市值 {weight:.1f}%",
                    "source": "规则:仓位分布",
                    "time": stamp,
                })

    order = {"high": 0, "medium": 1, "low": 2}
    items.sort(key=lambda x: order.get(x["level"], 3))

    return {
        "status": "ok",
        "source": "本地行情库 + 持仓（规则引擎）",
        "as_of": s["as_of_date"],
        "note": "共 7 条规则：市场宽度/涨停腰斩/跌停家数/赚钱效应/情绪冰点/持仓止损/集中度",
        "data": {"items": items},
    }


def _portfolio() -> dict[str, Any]:
    """持仓仪表盘：读手动录入的持仓，行情价补浮盈。"""
    try:
        with session_scope() as db:
            rows = db.query(Position).filter(Position.status == "holding").all()
            items = [
                {
                    "position_id": r.position_id, "stock_code": r.stock_code,
                    "stock_name": r.stock_name, "avg_cost": float(r.avg_cost or 0),
                    "quantity": int(r.quantity or 0), "stop_loss": r.stop_loss,
                    "note": r.note or "",
                }
                for r in rows
            ]
    except Exception as exc:  # noqa: BLE001
        return {
            "status": "degraded",
            "source": "本地库（positions）",
            "as_of": AS_OF,
            "note": f"持仓库读取失败：{type(exc).__name__}: {exc}",
            "data": None,
        }

    if not items:
        return {
            "status": "ok",
            "source": "手动录入持仓（positions 表）",
            "as_of": datetime.now().strftime("%Y-%m-%d"),
            "note": "还没有持仓记录，去「持仓」页添加",
            "data": {
                "summary": {"total_pnl": 0, "total_pnl_pct": 0, "today_pnl": 0, "match_score": None},
                "positions": [],
                "advices": [],
            },
        }

    codes = sorted({i["stock_code"] for i in items})
    quotes = positions_repo.prices(codes)
    enriched = [positions_repo.enrich(i, quotes.get(i["stock_code"])) for i in items]
    value = sum(e["market_value"] or 0 for e in enriched)
    cost = sum(e["cost_value"] or 0 for e in enriched)
    pnl = sum(e["pnl"] or 0 for e in enriched)
    today = sum(e["today_pnl"] or 0 for e in enriched)

    positions = [
        {
            "code": e["stock_code"],
            "name": e["stock_name"],
            "cost": round(e["avg_cost"], 3),
            "price": e["price"],
            "pnl_pct": e["pnl_pct"],
            "weight": round((e["market_value"] or 0) / value * 100, 1) if value else 0,
            "hot_board": (e.get("note") or "")[:12],
        }
        for e in sorted(enriched, key=lambda x: -(x["market_value"] or 0))
    ]

    advices = []
    for e in enriched:
        if e["stop_loss"] and e["price"] is not None and e["price"] <= float(e["stop_loss"]):
            advices.append({
                "code": e["stock_code"], "action": "reduce",
                "reason": f"现价 {e['price']:.2f} 已跌破止损 {float(e['stop_loss']):.2f}",
                "trigger": "立即处理",
            })
        elif e["to_stop_pct"] is not None and e["to_stop_pct"] < 3:
            advices.append({
                "code": e["stock_code"], "action": "watch",
                "reason": f"距止损仅 {e['to_stop_pct']:.1f}%",
                "trigger": "跌破即卖",
            })

    return {
        "status": "ok",
        "source": "手动录入持仓（positions 表）+ 本地行情库",
        "as_of": datetime.now().strftime("%Y-%m-%d"),
        "note": "盈亏按最新收盘价计算；未扣交易税费",
        "data": {
            "summary": {
                "total_pnl": round(pnl, 2),
                "total_pnl_pct": round(pnl / cost * 100, 2) if cost else 0,
                "today_pnl": round(today, 2),
                "match_score": None,
            },
            "positions": positions,
            "advices": advices[:3],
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