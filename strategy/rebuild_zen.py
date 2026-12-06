#!/usr/bin/env python3
"""重建 zen 因子库近 N 天的数据。

背景（2026-12-02 定位）：
  zvt 的 TrendingFactor 在「进行中的笔」上不输出 fenxing_power（恒为 NULL）。
  每天运行时最新一根 K 线正好是进行中的笔，这个 NULL 被 need_persist=True 写进库；
  下次再跑，zvt 判定该行已存在 → "no need to compute" → 永不重算。
  结果是：某一天没当场确认的底分型，会永久丢失。
  实测 11-16 之后除 603/605 段外，全市场分型列几乎全空。

做法：删除近 N 天的因子行，让 zvt 用完整上下文重新计算并落库。
用法：
  python3 rebuild_zen.py --dry-run        # 只看要删多少
  python3 rebuild_zen.py --cutoff 2026-09-01
"""
import os, sys, io, contextlib, sqlite3, shutil, time
from datetime import datetime

sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")
os.environ.setdefault("ZVT_HOME", "/home/ubuntu/zvt-home")

DB = os.path.expanduser("~/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db")
META = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
START = "2025-01-01"
END = "2026-12-02"
DEFAULT_CUTOFF = "2026-09-01"
BATCH = 50


def universe():
    """与策略一致的股票池：沪深主板 + 创业板，排除科创/ST。"""
    c = sqlite3.connect("file:%s?mode=ro" % META, uri=True)
    rows = c.execute("""
        SELECT entity_id FROM stock
        WHERE exchange IN ('sh','sz')
        AND (code >= '600000' OR code >= '000000' AND code < '003000'
             OR code >= '300000' AND code < '302000')
        AND code < '688000'
        AND (name IS NULL OR name NOT LIKE '%ST%')
        ORDER BY code
    """).fetchall()
    c.close()
    return [r[0] for r in rows]


def verify(cutoff):
    c = sqlite3.connect("file:%s?mode=ro" % DB, uri=True)
    print("\n=== 重建后校验：非空 fenxing_power 按日期 × 代码段 ===")
    for r in c.execute("""
        SELECT substr(timestamp,1,10) d, COUNT(*) n, COUNT(fenxing_power) k
        FROM stock_1d_zen_factor GROUP BY d ORDER BY d DESC LIMIT 10
    """):
        print("  %s  总%5d  非空%5d  (%.1f%%)" % (r[0], r[1], r[2], r[2] * 100.0 / max(r[1], 1)))
    print("\n=== 分段抽查（近 3 个交易日）===")
    from collections import Counter
    for d in [x[0] for x in c.execute(
            "SELECT DISTINCT substr(timestamp,1,10) FROM stock_1d_zen_factor "
            "ORDER BY timestamp DESC LIMIT 3")]:
        seg = Counter()
        for (e,) in c.execute(
                "SELECT entity_id FROM stock_1d_zen_factor "
                "WHERE substr(timestamp,1,10)=? AND fenxing_power IS NOT NULL", (d,)):
            seg[e.replace("stock_sh_", "").replace("stock_sz_", "")[:3]] += 1
        print("  %s : %s" % (d, dict(sorted(seg.items()))))
    c.close()


def main():
    cutoff = DEFAULT_CUTOFF
    if "--cutoff" in sys.argv:
        cutoff = sys.argv[sys.argv.index("--cutoff") + 1]
    dry = "--dry-run" in sys.argv

    eids = universe()
    con = sqlite3.connect(DB)
    todo = con.execute(
        "SELECT COUNT(*) FROM stock_1d_zen_factor WHERE substr(timestamp,1,10)>=?", (cutoff,)
    ).fetchone()[0]
    print("股票池: %d 只 | 截止日: %s | 待删行数: %d" % (len(eids), cutoff, todo))
    if dry:
        con.close()
        print("--dry-run，未做任何修改")
        return

    # 1) 备份
    if os.path.exists(DB):
        bak = DB + ".bak." + datetime.now().strftime("%Y%m%d_%H%M%S")
        print("备份因子库 → %s" % bak)
        shutil.copy2(DB, bak)
    # 2) 删除
    con.execute("DELETE FROM stock_1d_zen_factor WHERE substr(timestamp,1,10)>=?", (cutoff,))
    con.commit()
    left = con.execute(
        "SELECT COUNT(*) FROM stock_1d_zen_factor WHERE substr(timestamp,1,10)>=?", (cutoff,)
    ).fetchone()[0]
    print("删除完成，剩余待删: %d（应为 0）" % left)
    con.close()

    # 3) 重算
    from zvt.factors.zen.zen_factor import TrendingFactor
    t0 = time.time()
    ok = fail = 0
    for i in range(0, len(eids), BATCH):
        batch = eids[i:i + BATCH]
        try:
            f = TrendingFactor(entity_ids=batch, start_timestamp=START, end_timestamp=END,
                               provider="em", need_persist=True,
                               only_load_factor=False, only_compute_factor=False)
            with contextlib.redirect_stdout(io.StringIO()):
                f.compute()
            ok += 1
        except Exception as e:
            fail += 1
            print("  ⚠️ 批次 %d/%d 失败: %s: %s"
                  % (i // BATCH + 1, (len(eids) + BATCH - 1) // BATCH, type(e).__name__, e))
        if (i // BATCH + 1) % 10 == 0:
            print("  进度 %d/%d 只 | 成功批次 %d 失败 %d | 用时 %.0fs"
                  % (min(i + BATCH, len(eids)), len(eids), ok, fail, time.time() - t0))

    print("\n重算完成：成功批次 %d，失败批次 %d，总用时 %.0f 分钟"
          % (ok, fail, (time.time() - t0) / 60))
    verify(cutoff)


if __name__ == "__main__":
    main()
