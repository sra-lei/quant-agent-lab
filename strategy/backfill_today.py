#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补当日 K 线：incremental_sync.py 的 stock_zh_a_daily 端点收盘当日取不到 T 日，
改用 ak.stock_zh_a_hist 逐只补 T 日（qfq，成交量 手 -> 股 ×100）"""
import warnings
warnings.filterwarnings('ignore')
import os, sqlite3, sys, time
from datetime import datetime
import akshare as ak
from concurrent.futures import ThreadPoolExecutor, as_completed

TARGET = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime('%Y%m%d')
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
TARGET_TS = f"{TARGET[:4]}-{TARGET[4:6]}-{TARGET[6:8]} 00:00:00"


def get_codes():
    con = sqlite3.connect(DB)
    rows = con.execute("SELECT DISTINCT code, entity_id FROM stock_1d_hfq_kdata").fetchall()
    con.close()
    return rows


def fetch(args):
    code, eid = args
    try:
        df = ak.stock_zh_a_hist(symbol=code, period='daily',
                                start_date=TARGET, end_date=TARGET, adjust='qfq')
    except Exception as e:
        return (code, 0, 'fail:%s' % str(e)[:40])
    if df is None or len(df) == 0:
        return (code, 0, 'empty')
    try:
        row = df.iloc[-1]
        d = str(row['日期']).replace('-', '')
        if d != TARGET:
            return (code, 0, 'stale:%s' % d)
        rec = (f"{eid}_{d}", eid, code, '', '1d', 'em',
               float(row['开盘']), float(row['收盘']), float(row['最高']), float(row['最低']),
               float(row['成交量']) * 100.0, float(row['成交额']),
               0.0, 0.0, False, False, TARGET_TS)
    except Exception as e:
        return (code, 0, 'parse:%s' % str(e)[:40])
    try:
        con = sqlite3.connect(DB, timeout=60)
        con.execute("PRAGMA journal_mode=WAL")
        con.executemany("""INSERT OR REPLACE INTO stock_1d_hfq_kdata
            (id, entity_id, code, name, level, provider, open, close, high, low,
             volume, turnover, change_pct, turnover_rate, is_limit_up, is_limit_down, timestamp)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", [rec])
        con.commit()
        con.close()
    except Exception as e:
        return (code, 0, 'db:%s' % str(e)[:40])
    return (code, 1, 'ok')


def main():
    t0 = time.time()
    codes = get_codes()
    print("目标日期 %s，待补 %d 只" % (TARGET, len(codes)), flush=True)
    ok = rec = 0
    fails = []
    with ThreadPoolExecutor(max_workers=16) as ex:
        futs = {ex.submit(fetch, c): c for c in codes}
        for i, f in enumerate(as_completed(futs)):
            try:
                code, n, st = f.result()
            except Exception as e:
                continue
            if st == 'ok':
                ok += 1
                rec += n
            elif st == 'empty':
                pass
            else:
                fails.append((code, st))
            if (i + 1) % 500 == 0:
                print("  进度 %d/%d 成功 %d 失败 %d  %.0fs" % (i + 1, len(codes), ok, len(fails), time.time() - t0), flush=True)
    print("DONE ok=%d 新增K线=%d 失败=%d 耗时=%.0fs" % (ok, rec, len(fails), time.time() - t0), flush=True)
    for c, s in fails[:15]:
        print("  fail", c, s, flush=True)


if __name__ == '__main__':
    main()
