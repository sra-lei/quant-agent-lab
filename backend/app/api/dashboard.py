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

from app.core import cache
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


def _fuyao_limit_stats(refresh: bool = False) -> dict[str, Any] | None:
    """取复要的涨跌停统计与三池；不可用时返回 None，由调用方回退本地计算。

    一次请求里只调一次，四个模块共用（早期版本每个模块各调一次）。
    """
    try:
        from app.data.fuyao_provider import FuyaoProvider

        return FuyaoProvider().limit_stats(None, refresh=refresh)
    except Exception:  # noqa: BLE001
        return None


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


def _panorama(s: dict[str, Any] | None, fy: dict[str, Any] | None,
              market_error: str | None = None) -> dict[str, Any]:
    """全景态势：由本地行情库实时计算，不再使用 mock。"""
    if s is None:
        return {
            "status": "degraded",
            "source": "本地库（em_stock_1d_kdata）",
            "as_of": AS_OF,
            "note": f"行情库读取失败：{market_error or '未知错误'}",
            "data": None,
        }
    t = s["today"]

    evidences = list(s["evidences"])
    source = "本地库 em_stock_1d_kdata（实时计算）"
    brief = s["brief"]
    conflict = _conflict_text(s)
    tt = dict(t)
    note = "情绪指数为本地合成口径，非外部指数"
    if fy and fy.get("stat"):
        st = fy["stat"]
        lu = st.get("limit_up_stock_count")
        ld = fy.get("limit_down_total")
        seal = st.get("seal_rate")
        touched = st.get("touched_limit_up_stock_count")
        evidences = [
            {"label": "涨跌家数", "value": f"{int(t['up'])} / {int(t['down'])}",
             "change": f"中位 {t['med']:+.2f}%"},
            {"label": "涨停/跌停", "value": f"{lu} / {ld}",
             "change": f"封板率 {seal * 100:.1f}%" if seal is not None else ""},
            {"label": "情绪指数", "value": f"{t['idx']:.1f}", "change": f"{t['delta']:+.1f}"},
        ]
        source = "复要（涨跌停）+ 本地库（涨跌家数）"
        note = (f"涨跌停/封板率来自复要（含 ST/科创/北交，触及涨停 {touched} 家）；"
                f"涨跌家数与中位涨幅来自本地库（剔除 ST/科创/北交）")
        # 文案里的涨停/跌停数也要用同一份数据，否则和上面标签互相矛盾
        if lu is not None:
            tt["lu"] = int(lu)
        if ld is not None:
            tt["ld"] = int(ld)
        brief = market.build_brief(tt, t["idx"], s["phase"]["label"])
        conflict = _conflict_text({"today": tt})

    return {
        "status": "ok",
        "source": source,
        "as_of": s["as_of_date"],
        "note": note,
        "data": {
            "brief": brief,
            "phase": s["phase"],
            "sentiment_index": {
                "today": t["idx"],
                "yesterday": t["prev_idx"],
                "delta": t["delta"],
                "trend_5d": s["trend_5d"],
            },
            "core_conflict": {"text": conflict, "evidences": evidences},
        },
    }


def _sentiment(s: dict[str, Any] | None, fy: dict[str, Any] | None,
               market_error: str | None = None) -> dict[str, Any]:
    """情绪脉搏：连续 60 个交易日的情绪指数序列 + 当日极端标的。"""
    if s is None:
        return {
            "status": "degraded",
            "source": "本地库（em_stock_1d_kdata）",
            "as_of": AS_OF,
            "note": f"行情库读取失败：{market_error or '未知错误'}",
            "data": None,
        }
    extremes = s["extremes"]
    source = "本地库 em_stock_1d_kdata（实时计算）"
    note = "指数由涨跌家数、中位涨幅、涨跌停家数合成；连板数按涨跌幅阈值判定"

    if fy and fy.get("limit_up"):
        hot = sorted(fy["limit_up"], key=lambda r: -(r.get("continue_day_cnt") or 0))[:3]
        cold = sorted(fy.get("limit_down") or [], key=lambda r: r.get("price_change_ratio_pct") or 0)[:2]
        extremes = [
            {"type": "stock", "code": r.get("ticker", ""), "name": r.get("name", ""),
             "reason": f"{r.get('continue_day_text') or '首板'}，{r.get('limit_up_reason') or '无题材备注'}",
             "side": "hot"}
            for r in hot
        ] + [
            {"type": "stock", "code": r.get("ticker", ""), "name": r.get("name", ""),
             "reason": f"跌停 {r.get('price_change_ratio_pct', 0):.2f}%",
             "side": "cold"}
            for r in cold
        ]
        source = "复要（涨停/跌停池）+ 本地库（情绪序列）"
        note = "极端标的取复要涨停池按连板数排序；情绪序列仍由本地库合成"

    return {
        "status": "ok",
        "source": source,
        "as_of": s["as_of_date"],
        "note": note,
        "data": {"series": s["series"], "ma20": s["ma20"], "extremes": extremes},
    }


def _opportunity(s: dict[str, Any] | None, fy: dict[str, Any] | None,
                 market_error: str | None = None) -> dict[str, Any]:
    """机会雷达：五个维度与行业推荐全部由行情库计算。"""
    if s is None:
        return {
            "status": "degraded",
            "source": "本地库（em_stock_1d_kdata + 申万行业）",
            "as_of": AS_OF,
            "note": f"行情库读取失败：{market_error or '未知错误'}",
            "data": None,
        }
    opp = s.get("opportunity") or {}

    if not opp.get("axes"):
        return {
            "status": "degraded",
            "source": "本地库（em_stock_1d_kdata + 申万行业）",
            "as_of": s.get("as_of_date", AS_OF),
            "note": f"行业聚合失败：{opp.get('error') or '数据不足'}",
            "data": None,
        }

    picks = opp["picks"]
    source = "本地库（行情 + 申万一级行业 31 个）"
    note = "量能强度用成交额代理；推荐按涨停家数优先排序"

    # 有复要时，推荐方向改用「涨停题材」——游资跟随的是题材不是行业
    if fy and fy.get("limit_up"):
        from collections import Counter

        counter: Counter[str] = Counter()
        rep: dict[str, str] = {}
        for r in fy["limit_up"]:
            for tag in [x.strip() for x in (r.get("limit_up_reason") or "").split("+") if x.strip()]:
                counter[tag] += 1
                rep.setdefault(tag, str(r.get("name") or ""))
        total = max(len(fy["limit_up"]), 1)
        if counter:
            picks = [
                {"direction": tag, "conviction": round(n / total, 2),
                 "reason": f"{n} 家涨停提及，代表 {rep.get(tag, '')}"}
                for tag, n in counter.most_common(3)
            ]
            source = "复要（涨停题材）+ 本地库（雷达维度）"
            note = "推荐方向为当日涨停原因聚合；雷达维度仍由本地行情计算"

    return {
        "status": "ok",
        "source": source,
        "as_of": s["as_of_date"],
        "note": note,
        "data": {
            "axes": ["题材热度", "量能强度", "赚钱效应", "持续性", "拥挤度"],
            "today": opp["axes"],
            "ma5": opp["axes_ma5"],
            "picks": picks,
        },
    }


def _risks(s: dict[str, Any] | None, fy: dict[str, Any] | None,
           market_error: str | None = None) -> dict[str, Any]:
    """风险预警：全部由本地行情库 + 持仓实时计算，没有命中就返回空列表。"""
    if s is None:
        return {
            "status": "degraded",
            "source": "本地库（em_stock_1d_kdata）",
            "as_of": AS_OF,
            "note": f"行情库读取失败：{market_error or '未知错误'}",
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

    if fy and fy.get("stat"):
        st = fy["stat"]
        seal = st.get("seal_rate")
        touched = st.get("touched_limit_up_stock_count") or 0
        lu_n = st.get("limit_up_stock_count") or 0
        if seal is not None and seal < 0.5:
            items.append({
                "level": "high",
                "title": "封板率跌破 50%",
                "evidence": f"涨停 {lu_n} 家 / 触及涨停 {touched} 家 = 封板率 {seal * 100:.1f}%",
                "source": "复要:涨停统计",
                "time": stamp,
            })
        broke_n = fy.get("limit_break_total") or 0
        if broke_n and lu_n and broke_n >= lu_n * 0.8:
            items.append({
                "level": "medium",
                "title": "炸板数量偏高",
                "evidence": f"炸板 {broke_n} 家，接近涨停家数 {lu_n} 家，接力风险大",
                "source": "复要:炸板池",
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
def dashboard(
    date_: str | None = Query(default=None, alias="date"),
    refresh: bool = Query(default=False, description="跳过缓存强制重算"),
) -> dict[str, Any]:
    # 一次请求只算一次：复要统计 + 本地行情快照，四个模块共用
    # （之前每个模块各调一次，refresh 时等于重算 4 遍）
    fy = _fuyao_limit_stats(refresh=refresh)
    try:
        snap = market.snapshot(force=refresh)
        market_error = None
    except Exception as exc:  # noqa: BLE001
        snap, market_error = None, f"{type(exc).__name__}: {exc}"

    modules = {
        "panorama": _panorama(snap, fy, market_error),
        "sentiment": _sentiment(snap, fy, market_error),
        "opportunity": _opportunity(snap, fy, market_error),
        "risks": _risks(snap, fy, market_error),
        "portfolio": _portfolio(),
    }
    degraded = [k for k, v in modules.items() if v["status"] != "ok"]
    as_of = date_ or next(
        (m["as_of"] for m in modules.values() if m.get("status") == "ok" and m.get("as_of")), AS_OF
    )

    # 用最近一次 snapshot 的元信息：再调一次会得到"命中"，反而不准
    market_cache = market.last_cache_meta()

    return {
        "as_of": as_of,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "mock": len(degraded) == len(modules),
        "degraded_modules": degraded,
        #: 暂时不展示的模块与原因（数据源缺失），前端不渲染
        "pending_modules": [
            {"key": "capital_flow", "label": "资金博弈图", "reason": "缺资金流数据源（东财 push2 不可达）"}
        ],
        "cache": {
            "mode": "intraday" if cache.is_trading_session() else "closed",
            "hit": bool(market_cache.get("hit")),
            "source": market_cache.get("source"),
            "age_s": market_cache.get("age_s"),
            "ttl_s": market_cache.get("ttl_s"),
            "refreshed": refresh,
        },
        "modules": modules,
    }