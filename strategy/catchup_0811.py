#!/usr/bin/env python3
"""定向补同步 2026-08-11 缺失K线（incremental_sync 因 database is locked 崩溃于 1905/4400）
只拉 20260811 一天缺失股票，跳过已有。修复：sqlite busy_timeout=30s + WAL 防并发写锁崩溃。
"""
import warnings, os, sqlite3, time, sys
warnings.filterwarnings('ignore')
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

# ---- 锁修复：所有 sqlite3.connect 默认 30s busy timeout + WAL ----
_orig_connect = sqlite3.connect
def _patched_connect(*args, **kwargs):
    kwargs.setdefault('timeout', 30)
    conn = _orig_connect(*args, **kwargs)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
    except Exception:
        pass
    return conn
sqlite3.connect = _patched_connect

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from incremental_sync import sync_one_stock, sync_stock_meta

TARGET = "20260811"
ZVT_DATA_DIR = os.path.expanduser('~/zvt-home/data/em')

def main():
    print("=" * 55)
    print("定向补同步 2026-08-11 (incremental_sync 锁崩溃修复)")
    print(f"时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print("=" * 55)

    stocks = sync_stock_meta()

    db_path = os.path.join(ZVT_DATA_DIR, 'em_stock_1d_hfq_kdata.db')
    conn = sqlite3.connect(db_path)
    have = set(r[0] for r in conn.execute(
        "SELECT DISTINCT entity_id FROM stock_1d_hfq_kdata WHERE timestamp LIKE '2026-08-11%'"))
    conn.close()
    print(f"  已有 8/11 数据的股票: {len(have)} 只")

    tasks = []
    for _, row in stocks.iterrows():
        raw = str(row['代码']).strip()
        if not raw.startswith(('sh60', 'sz00', 'sz30')):
            continue
        exchange, code = raw[:2], raw[2:]
        eid = f"stock_{exchange}_{code}"
        if eid in have:
            continue
        tasks.append((raw, eid, TARGET, TARGET))

    print(f"  需补同步: {len(tasks)} 只")
    if not tasks:
        print("\n✅ 无需补同步")
        return

    print(f"\n📦 开始补同步（并发20）...")
    success, total = 0, 0
    start = time.time()
    with ThreadPoolExecutor(max_workers=20) as ex:
        futs = {ex.submit(sync_one_stock, t): t for t in tasks}
        for i, fut in enumerate(as_completed(futs)):
            try:
                code, n, status = fut.result()
            except Exception as e:
                print(f"  线程异常: {e}")
                continue
            if status == 'ok':
                success += 1; total += n
            elif status.startswith('empty'):
                success += 1
            if (i + 1) % 300 == 0:
                el = time.time() - start
                print(f"  进度: {i+1}/{len(tasks)} | 成功: {success} | {el:.0f}s")

    print(f"\n  ✅ 补同步完成! 成功 {success} 只 | 新增K线 {total} 条 | 耗时 {time.time()-start:.0f}s")

    # 验证
    conn = sqlite3.connect(db_path)
    n = conn.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata WHERE timestamp LIKE '2026-08-11%'").fetchone()[0]
    conn.close()
    print(f"  ✅ 验证: 8/11 数据现共 {n} 条 (预期 ~4400)")

if __name__ == '__main__':
    main()
