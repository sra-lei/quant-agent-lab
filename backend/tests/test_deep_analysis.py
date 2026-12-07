"""个股深度分析：综合分析拿到的上下文只含完成的报告，且单份有截断。"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.deep_analysis import CTX_PER_REPORT, _composite_context  # noqa: E402


def _step(key: str, status: str, output: str) -> dict:
    return {"key": key, "label": key, "status": status, "output": output}


def test_composite_context_skips_failed_steps():
    steps = [
        _step("equity", "done", "基本面结论"),
        _step("quant", "failed", "这行不该出现在上下文里"),
        _step("macro", "done", "宏观结论"),
    ]
    ctx = _composite_context(steps)
    labels = [r["分析师"] for r in ctx["analyst_reports"]]
    assert labels == ["equity", "macro"]
    assert all("不该出现" not in r["结论"] for r in ctx["analyst_reports"])


def test_composite_context_truncates_long_reports():
    steps = [_step("equity", "done", "x" * (CTX_PER_REPORT + 500))]
    ctx = _composite_context(steps)
    text = ctx["analyst_reports"][0]["结论"]
    assert len(text) < CTX_PER_REPORT + 100
    assert text.startswith("x" * 100)
    assert "已截断" in text


def test_composite_context_empty_when_all_failed():
    assert _composite_context([_step("equity", "failed", "err")]) == {"analyst_reports": []}
