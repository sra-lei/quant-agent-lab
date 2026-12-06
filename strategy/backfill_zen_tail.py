"""补回因子库尾部缺口。

事故背景（2026-12-04）
--------------------
`daily_er_mai.py` 的 `refresh_recent_zen_factors()` 会先删掉最近 N 个交易日的因子行，
再由 zvt 扫描时重算。若此刻有别的进程在读因子库（sqlite 回滚日志模式下读锁会挡住写），
zvt 的 `save state` 会报 `database is locked` 并放弃该批次 → 那批股票的尾部因子就永久缺失。

修复思路
--------
对「缺少目标日因子行」的股票，重算其最后一条记录到目标日的区间并落库。
只补缺失的，不动已有数据。

用法
----
    python backfill_zen_tail.py 2026-12-03          # 补到指定日期
    python backfill_zen_tail.py 2026-12-03 --dry    # 只统计缺多少
"""

from __future__ import annotations

import contextlib
import io
import os
import sqlite3
import sys
import time

ZEN = os.path.expanduser("~/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db")
BATCH = 50


def missing_entities(target: str) -> list[str]:
    conn = sqlite3.connect(f"file:{ZEN}?mode=ro", uri=True)
    try:
        have = {
            r[0]
            for r in conn.execute(
                "SELECT DISTINCT entity_id FROM stock_1d_zen_factor WHERE substr(timestamp,1,10)=?",
                (target,),
            )
        }
        allx = [r[0] for r in conn.execute("SELECT DISTINCT entity_id FROM stock_1d_zen_factor")]
    finally:
        conn.close()
    return [e for e in allx if e not in have]


def main() -> None:
    target = sys.argv[1] if len(sys.argv) > 1 else "2026-12-03"
    dry = "--dry" in sys.argv

    miss = missing_entities(target)
    print(f"目标日 {target}：缺失 {len(miss)} 只", file=sys.stderr)
    if dry or not miss:
        return

    sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")
    from zvt.factors.zen.zen_factor import TrendingFactor

    ok = fail = 0
    t0 = time.time()
    for i in range(0, len(miss), BATCH):
        batch = miss[i:i + BATCH]
        try:
            f = TrendingFactor(
                entity_ids=batch,
                start_timestamp="2025-01-01",
                end_timestamp=target,
                provider="em",
                need_persist=True,
                only_load_factor=False,
                only_compute_factor=False,
            )
            # zvt 会把整张 DataFrame 打到 stdout，必须吞掉
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                f.compute()
            ok += len(batch)
        except Exception as exc:  # noqa: BLE001
            fail += len(batch)
            print(f"  ⚠️ 批次 {i // BATCH + 1} 失败: {type(exc).__name__}: {exc}", file=sys.stderr)
        if (i // BATCH + 1) % 10 == 0:
            print(f"  进度 {min(i + BATCH, len(miss))}/{len(miss)} | 成功 {ok} 失败 {fail} "
                  f"| {time.time() - t0:.0f}s", file=sys.stderr)

    print(f"完成：成功 {ok}，失败 {fail}，用时 {(time.time() - t0) / 60:.1f} 分钟", file=sys.stderr)

    conn = sqlite3.connect(f"file:{ZEN}?mode=ro", uri=True)
    n = conn.execute(
        "SELECT COUNT(DISTINCT entity_id) FROM stock_1d_zen_factor WHERE substr(timestamp,1,10)=?",
        (target,),
    ).fetchone()[0]
    conn.close()
    print(f"校验：{target} 现有 {n} 只（应有约 4385）", file=sys.stderr)


if __name__ == "__main__":
    main()
