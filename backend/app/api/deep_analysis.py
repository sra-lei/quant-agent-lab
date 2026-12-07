"""个股深度分析：一次任务跑完复刻进来的评估流程。

流程（与 TradingAgents 的拓扑一致）：

    基本面 / 量化 / 宏观 / 风险   →   综合分析

四个分析师并行跑，任一失败不影响其它；综合分析最后跑，输入里带上四份结论，
所以它做的是「汇总 + 冲突裁决」，而不是把四个人的活再干一遍。

进度是逐步落的：每完成一个智能体就把快照写进 `deep_analysis_runs.steps`，
前端轮询就能看到「谁在跑、谁跑完了」，不用等整单结束。
"""

from __future__ import annotations

import json
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents.config_agent import run_config_agent
from app.api.reports import save_report
from app.db.models import AgentConfigRow, DeepAnalysisRun
from app.db.session import session_scope

router = APIRouter(prefix="/api/deep-analysis")

#: (key, agent_id, label) —— 顺序即前端 tab 的顺序
ANALYSTS: list[tuple[str, str, str]] = [
    ("equity", "custom_ta_equity", "基本面"),
    ("quant", "custom_ta_quant", "量化"),
    ("macro", "custom_ta_macro", "宏观"),
    ("risk", "custom_ta_risk", "风险"),
]
COMPOSITE: tuple[str, str, str] = ("full", "custom_ta_full", "综合分析")

#: 综合分析看到的单份报告截断长度：四份合起来别把 prompt 撑爆
CTX_PER_REPORT = 2000

_write_lock = threading.Lock()


class CreateIn(BaseModel):
    code: str = Field(..., min_length=4, max_length=12)
    question: str = ""
    #: 只跑指定角度（key），默认全跑
    analysts: list[str] | None = None


def _run_id() -> str:
    return f"deep_{datetime.now().strftime('%Y%m%d')}_{uuid.uuid4().hex[:8]}"


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _data_as_of(code: str) -> str:
    """这次分析用到的数据快照日（该股票本地日线的最后一根）。

    缓存按「数据没变就不重算」生效：同一只票、同一交易日、同样的问题，
    直接复用上次的报告；第二天数据更新，快照日变了，自然重新分析。
    """
    import os
    import sqlite3

    path = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        try:
            row = conn.execute(
                "select max(substr(timestamp, 1, 10)) from stock_1d_kdata where code = ?", (code,)
            ).fetchone()
        finally:
            conn.close()
        return (row[0] if row and row[0] else "") or datetime.now().strftime("%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return datetime.now().strftime("%Y-%m-%d")


def _row_to_dict(row: DeepAnalysisRun) -> dict[str, Any]:
    return {
        "run_id": row.run_id,
        "code": row.code,
        "stock_name": row.stock_name or "",
        "question": row.question or "",
        "status": row.status,
        "steps": row.steps or [],
        "error": row.error,
        "created_at": row.created_at.isoformat(timespec="seconds") if row.created_at else None,
        "finished_at": row.finished_at.isoformat(timespec="seconds") if row.finished_at else None,
    }


def _stock_name(code: str) -> str:
    """查本地元数据拿股票名；查不到就留空，不编造。"""
    import os
    import sqlite3

    path = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
    try:
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        try:
            row = conn.execute("select name from stock where code = ? limit 1", (code,)).fetchone()
            return (row[0] if row else "") or ""
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return ""


def _load_agent(db: Session, agent_id: str) -> dict[str, Any] | None:
    row = db.get(AgentConfigRow, agent_id)
    if row is None or not row.enabled:
        return None
    # 复用 agent_configs 的序列化，避免两处字段漂移
    from app.api.agent_configs import _row_to_dict as config_to_dict

    return config_to_dict(row)


def _persist(run_id: str, *, steps: list[dict[str, Any]] | None = None,
             status: str | None = None, error: str | None = None,
             finished: bool = False) -> None:
    """把进度写回库；多线程下用锁串行化，避免 SQLite 写冲突。"""
    with _write_lock, session_scope() as db:
        row = db.get(DeepAnalysisRun, run_id)
        if row is None:
            return
        if steps is not None:
            row.steps = steps
        if status is not None:
            row.status = status
        if error is not None:
            row.error = error
        if finished:
            row.finished_at = datetime.now()


def _run_one(spec: tuple[str, str, str], code: str, question: str,
             data_as_of: str = "", extra: dict[str, Any] | None = None,
             source_reports: list[str] | None = None) -> dict[str, Any]:
    """跑单个智能体，返回步骤快照（不抛异常，失败写进 error）。"""
    key, agent_id, label = spec
    step: dict[str, Any] = {
        "key": key,
        "agent_id": agent_id,
        "label": label,
        "status": "running",
        "output": "",
        "error": None,
        "tokens": 0,
        "rounds": 0,
        "report_id": None,
        "data_as_of": data_as_of,
        "started_at": _now_iso(),
        "finished_at": None,
    }
    if source_reports is not None:
        step["source_reports"] = list(source_reports)
    try:
        with session_scope() as db:
            config = _load_agent(db, agent_id)
        if config is None:
            raise RuntimeError(f"智能体不可用：{agent_id}（不存在或已下线）")

        payload: dict[str, Any] = {"code": code, "question": question}
        if extra:
            payload.update(extra)
        result = run_config_agent(config, payload)
        step["output"] = result.get("output") or ""
        step["tokens"] = int(result.get("tokens") or 0)
        step["rounds"] = int(result.get("rounds") or 0)

        if result.get("error"):
            raise RuntimeError(str(result["error"]))
        if not step["output"].strip():
            raise RuntimeError("智能体没有返回内容")

        with session_scope() as db:
            report = save_report(
                db,
                agent_id=agent_id,
                agent_name=config.get("name") or agent_id,
                output=step["output"],
                input_payload=payload,
                tool_calls=result.get("tool_calls") or [],
                tokens=step["tokens"],
                rounds=step["rounds"],
                mock=bool(result.get("mock")),
            )
            if report is not None:
                step["report_id"] = report.report_id
        step["status"] = "done"
    except Exception as exc:  # noqa: BLE001
        step["status"] = "failed"
        step["error"] = f"{type(exc).__name__}: {exc}"
    step["finished_at"] = _now_iso()
    return step


def _composite_context(steps: list[dict[str, Any]]) -> dict[str, Any]:
    """把已完成的四份报告摘要成综合分析的输入。"""
    reports = []
    for s in steps:
        if s["status"] != "done" or not s["output"]:
            continue
        text = s["output"].strip()
        if len(text) > CTX_PER_REPORT:
            text = text[:CTX_PER_REPORT] + "\n…（已截断）"
        reports.append({"分析师": s["label"], "结论": text})
    return {"analyst_reports": reports}


def _worker(run_id: str, code: str, question: str, keys: list[str]) -> None:
    selected = [s for s in ANALYSTS if s[0] in keys]
    want_composite = COMPOSITE[0] in keys
    data_as_of = _data_as_of(code)
    steps: list[dict[str, Any]] = [
        {
            "key": spec[0], "agent_id": spec[1], "label": spec[2],
            "status": "pending", "output": "", "error": None,
            "tokens": 0, "rounds": 0, "report_id": None,
            "data_as_of": data_as_of,
            "started_at": None, "finished_at": None,
        }
        for spec in selected
    ]
    if want_composite:
        steps.append({
            "key": COMPOSITE[0], "agent_id": COMPOSITE[1], "label": COMPOSITE[2],
            "status": "pending", "output": "", "error": None,
            "tokens": 0, "rounds": 0, "report_id": None,
            "data_as_of": data_as_of,
            "started_at": None, "finished_at": None,
        })

    _persist(run_id, steps=steps)

    def _index(key: str) -> int:
        return next(i for i, s in enumerate(steps) if s["key"] == key)

    # --- 四个分析师并行跑（LLM 是网络等待，本地工具只读）--------------------
    if selected:
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = {
                pool.submit(_run_one, spec, code, question, data_as_of): spec
                for spec in selected
            }
            for fut in as_completed(futures):
                spec = futures[fut]
                try:
                    done = fut.result()
                except Exception as exc:  # noqa: BLE001
                    done = {
                        "key": spec[0], "agent_id": spec[1], "label": spec[2],
                        "status": "failed", "output": "", "error": str(exc),
                        "tokens": 0, "rounds": 0, "report_id": None,
                        "data_as_of": data_as_of,
                        "started_at": None, "finished_at": _now_iso(),
                    }
                steps[_index(spec[0])] = done
                _persist(run_id, steps=list(steps))

    # --- 综合分析：读前四份结论，做汇总与冲突裁决 ---------------------------
    if want_composite:
        idx = _index(COMPOSITE[0])
        source_ids = [
            s.get("report_id") for s in steps
            if s["key"] != COMPOSITE[0] and s.get("status") == "done" and s.get("report_id")
        ]
        steps[idx]["status"] = "running"
        steps[idx]["started_at"] = _now_iso()
        _persist(run_id, steps=list(steps))
        steps[idx] = _run_one(
            COMPOSITE, code, question, data_as_of,
            extra=_composite_context(steps), source_reports=source_ids,
        )
        _persist(run_id, steps=list(steps))

    oks = [s for s in steps if s["status"] == "done"]
    status = "done" if len(oks) == len(steps) and steps else ("partial" if oks else "failed")
    _persist(run_id, steps=list(steps), status=status, finished=True)


@router.post("")
def create(body: CreateIn) -> dict[str, Any]:
    code = "".join(ch for ch in body.code if ch.isdigit())
    if len(code) != 6:
        raise HTTPException(status_code=400, detail="股票代码应为 6 位数字")

    keys = [s[0] for s in ANALYSTS] + [COMPOSITE[0]]
    if body.analysts:
        keys = [k for k in body.analysts if k in keys]
        if not keys:
            raise HTTPException(status_code=400, detail="没有可运行的分析角度")
        if COMPOSITE[0] in keys:
            # 综合依赖四个分析师，缺了就没得汇总
            keys = list(dict.fromkeys([s[0] for s in ANALYSTS] + keys))

    with session_scope() as db:
        available = {aid for _, aid, _ in list(ANALYSTS) + [COMPOSITE] if _load_agent(db, aid)}
        missing = [s[2] for s in list(ANALYSTS) + [COMPOSITE]
                   if s[0] in keys and s[1] not in available]
        if missing:
            raise HTTPException(
                status_code=409,
                detail=f"以下智能体不可用（未配置或已下线）：{'、'.join(missing)}",
            )
        row = DeepAnalysisRun(
            run_id=_run_id(),
            code=code,
            stock_name=_stock_name(code),
            question=body.question.strip(),
            status="running",
            steps=[],
        )
        db.add(row)
        db.flush()
        run_id = row.run_id

    threading.Thread(
        target=_worker, args=(run_id, code, body.question.strip(), keys), daemon=True,
    ).start()
    return {"run_id": run_id, "code": code, "status": "running"}


@router.get("")
def list_runs(
    limit: int = Query(20, ge=1, le=200),
    code: str | None = None,
) -> list[dict[str, Any]]:
    """历史分析列表；按代码筛可以长期回看某只票的全部记录。"""
    with session_scope() as db:
        query = db.query(DeepAnalysisRun)
        if code:
            query = query.filter(DeepAnalysisRun.code == code)
        rows = query.order_by(DeepAnalysisRun.created_at.desc()).limit(limit).all()
        return [_row_to_dict(r) for r in rows]


@router.get("/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    with session_scope() as db:
        row = db.get(DeepAnalysisRun, run_id)
        if row is None:
            raise HTTPException(status_code=404, detail="分析任务不存在")
        return _row_to_dict(row)
