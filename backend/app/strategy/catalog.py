"""策略注册表：key、名称、信号类型、研究结论状态。

状态决定前端徽标，避免把已证伪的策略当成可用信号：

- `falsified`  已证伪：做过样本外检验，优势不复现
- `partial`    部分成立：样本内有正向，样本外未复现
- `unverified` 未验证：只有代码和回测，没做样本外
"""

from __future__ import annotations

STRATEGIES: dict[str, dict[str, str]] = {
    "ermai": {
        "label": "日线二买",
        "kind": "event",
        "status": "partial",
        "note": "样本内 5,259 条，复盘胜率 42.6%、均值 -1.21%；定位是缩圈工具，不是盈利系统",
    },
    "zhongshu": {
        "label": "中枢突破",
        "kind": "event",
        "status": "unverified",
        "note": "首次突破上沿（确认 3/5 日 + 中枢成型 10 日），未做样本外检验",
    },
    "reversal": {
        "label": "横截面反转",
        "kind": "ranking",
        "status": "falsified",
        "note": "20 日优势样本内 100 分位，样本外两段独立窗口归零",
    },
    "momentum": {
        "label": "横截面动量",
        "kind": "ranking",
        "status": "falsified",
        "note": "与反转同源，样本外方向不稳定",
    },
    "lowvol": {
        "label": "低波动",
        "kind": "ranking",
        "status": "falsified",
        "note": "震荡市中低波组无超额，样本外不复现",
    },
}

#: 前端徽标
STATUS_META: dict[str, dict[str, str]] = {
    "falsified": {"text": "已证伪", "color": "red"},
    "partial": {"text": "部分成立", "color": "gold"},
    "unverified": {"text": "未验证", "color": "default"},
}


def label(strategy: str) -> str:
    return STRATEGIES.get(strategy, {}).get("label", strategy)


def kind(strategy: str) -> str:
    return STRATEGIES.get(strategy, {}).get("kind", "event")


def status(strategy: str) -> str:
    return STRATEGIES.get(strategy, {}).get("status", "unverified")
