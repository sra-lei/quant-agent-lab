"""两年回放：直接在干净因子库上复现「池A 二买结构」规则，生成历史信号。

为什么不用 trade_signals.db
--------------------------
管道只跑过 2026-07 起的部分日期，样本不够。因子库现在覆盖 2025-01 ~ 2026-12，
可以直接按同一套规则把历史上每个交易日都算一遍。

规则（与 daily_er_mai._s1_zvt_bottom 一致）
------------------------------------------
在某个分型日 f：
  1. fenxing_power > 0（底分型）
  2. current_direction == 'down'（回调笔）
  3. f 之前存在笔顶 bi_ding
  4. 该笔顶之前存在一买底 bi_di
  5. 一买底到分型 ≤ 90 天
  6. 分型日最低价 ≥ 一买底最低价 × 0.97（不破前低）
  7. 力度 > 0
  8. 收盘价距分型低点 ≤ 10%（不追高）

无前视偏差
----------
底分型要到**下一根 K 线**才能确认（需要右边那根的低点更高）。
所以：分型在 f，信号在 f+1 收盘后产生，f+2 开盘买入。
输出里 `trade_date` = 确认日（f+1），`signal_date` = 分型日（f），供回测脚本使用。
"""

from __future__ import annotations

import os
import sqlite3
import sys

import numpy as np
import pandas as pd

HOME = os.path.expanduser("~")
ZEN = f"{HOME}/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db"
OUT = f"{HOME}/zvt-home/data/replay_signals.csv"

FROM = os.environ.get("RP_FROM", "2025-04-01")  # 跳过开头的笔结构预热期
TO = os.environ.get("RP_TO", "2026-12-03")
WARMUP_DAYS = int(os.environ.get("RP_WARMUP", "60"))


def main() -> None:
    conn = sqlite3.connect(f"file:{ZEN}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    eids = [r[0] for r in conn.execute("SELECT DISTINCT entity_id FROM stock_1d_zen_factor")]
    rows_out: list[dict] = []
    stats = {"entities": 0, "fractals": 0, "no_ding": 0, "no_di": 0, "old_di": 0,
             "broke_low": 0, "chase": 0, "ok": 0}

    for n, eid in enumerate(eids, 1):
        cur = conn.execute(
            "SELECT substr(timestamp,1,10) d, close, low, fenxing_power, current_direction, bi_di, bi_ding "
            "FROM stock_1d_zen_factor WHERE entity_id=? ORDER BY timestamp",
            (eid,),
        )
        recs = cur.fetchall()
        if len(recs) < WARMUP_DAYS:
            continue
        stats["entities"] += 1
        d = np.array([r["d"] for r in recs])
        close = np.array([r["close"] if r["close"] is not None else np.nan for r in recs], float)
        low = np.array([r["low"] if r["low"] is not None else np.nan for r in recs], float)
        fx = np.array([r["fenxing_power"] if r["fenxing_power"] is not None else np.nan for r in recs], float)
        direction = np.array([(r["current_direction"] or "") for r in recs])
        di_idx = np.array([i for i, r in enumerate(recs) if r["bi_di"] and r["bi_di"] > 0], dtype=int)
        ding_idx = np.array([i for i, r in enumerate(recs) if r["bi_ding"] and r["bi_ding"] > 0], dtype=int)

        if len(di_idx) == 0 or len(ding_idx) == 0:
            continue

        dates_pd = pd.to_datetime(pd.Series(d))
        for i in range(WARMUP_DAYS, len(recs) - 1):
            if not (fx[i] > 0):
                continue
            stats["fractals"] += 1
            if direction[i] != "down":
                continue
            # 最近的笔顶（严格在 f 之前）
            pos = np.searchsorted(ding_idx, i, side="left") - 1
            if pos < 0:
                stats["no_ding"] += 1
                continue
            j = ding_idx[pos]
            pos2 = np.searchsorted(di_idx, j, side="left") - 1
            if pos2 < 0:
                stats["no_di"] += 1
                continue
            k = di_idx[pos2]
            if (dates_pd[i] - dates_pd[k]).days > 90:
                stats["old_di"] += 1
                continue
            if not np.isfinite(low[i]) or not np.isfinite(low[k]) or low[i] < low[k] * 0.97:
                stats["broke_low"] += 1
                continue
            # 确认日 = 下一根 K 线；用确认日收盘判断"不追高"
            conf = i + 1
            if not np.isfinite(close[conf]) or close[conf] / low[i] - 1 > 0.10:
                stats["chase"] += 1
                continue
            if not (FROM <= d[conf] <= TO):
                continue
            stats["ok"] += 1
            rows_out.append({
                "trade_date": d[conf],
                "signal_date": d[i],
                "entity_id": eid,
                "strength": float(fx[i]),
                "close": float(close[conf]),
                "low": float(low[i]),
                "prev_low": float(low[k]),
            })
        if n % 500 == 0:
            print(f"  进度 {n}/{len(eids)} 只 | 已生成 {stats['ok']} 条", file=sys.stderr)

    conn.close()
    df = pd.DataFrame(rows_out)
    if df.empty:
        print("没有生成任何信号", file=sys.stderr)
        return
    df["stock_code"] = df["entity_id"].str.split("_").str[-1]
    df.to_csv(OUT, index=False)
    days = df["trade_date"].nunique()
    print(f"股票 {stats['entities']} 只 | 分型 {stats['fractals']} 个")
    print(f"淘汰：无笔顶 {stats['no_ding']} / 无一买底 {stats['no_di']} / 一买底超 90 天 {stats['old_di']} / 破前低 {stats['broke_low']} / 追高 {stats['chase']}")
    print(f"✅ 生成 {len(df)} 条信号 | 覆盖 {days} 个交易日 | {df['trade_date'].min()} ~ {df['trade_date'].max()}")
    print(f"   平均每日 {len(df)/days:.1f} 条 | 力度≥0.10 占 {(df['strength']>=0.10).mean()*100:.1f}%")
    print(f"   已写入 {OUT}")


if __name__ == "__main__":
    main()
