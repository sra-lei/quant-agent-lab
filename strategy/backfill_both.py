#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补当日 K 线到「双表」：raw 原样 + hfq 按昨日因子缩放。

背景：库已拆成
  em_stock_1d_kdata.db      stock_1d_kdata      不复权（真实成交价）
  em_stock_1d_hfq_kdata.db  stock_1d_hfq_kdata  后复权（指标用）
新浪快照给的是真实价，只能原样写 raw 表；hfq 表必须乘 factor，
factor = hfq_close(前一交易日) / raw_close(同一日)。
不乘会在 hfq 序列里制造一根假巨阴（茅台 1485 vs 13162）。
"""
import warnings; warnings.filterwarnings('ignore')
import os, sqlite3, sys
from datetime import datetime
import akshare as ak

TARGET = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime('%Y%m%d')
BASE = os.path.expanduser('~/zvt-home/data/em')
RAW_DB = os.path.join(BASE, 'em_stock_1d_kdata.db')
HFQ_DB = os.path.join(BASE, 'em_stock_1d_hfq_kdata.db')
TS = "{} 00:00:00".format(f"{TARGET[:4]}-{TARGET[4:6]}-{TARGET[6:8]}")

def prev_day(con):
    d = con.execute("SELECT MAX(substr(timestamp,1,10)) FROM stock_1d_kdata WHERE substr(timestamp,1,10) < ?", (TS[:10],)).fetchone()[0]
    return d

raw_con = sqlite3.connect(RAW_DB, timeout=120); raw_con.execute("PRAGMA journal_mode=WAL")
hfq_con = sqlite3.connect(HFQ_DB, timeout=120); hfq_con.execute("PRAGMA journal_mode=WAL")
prev = prev_day(raw_con)
print("前一交易日:", prev, flush=True)

raw_prev = {r[0]: r[1] for r in raw_con.execute("SELECT entity_id, close FROM stock_1d_kdata WHERE substr(timestamp,1,10)=?", (prev,))}
hfq_prev = {r[0]: r[1] for r in hfq_con.execute("SELECT entity_id, close FROM stock_1d_hfq_kdata WHERE substr(timestamp,1,10)=?", (prev,))}
eid_by_code = {r[0]: r[1] for r in raw_con.execute("SELECT DISTINCT code, entity_id FROM stock_1d_kdata")}
print("库内股票数:", len(eid_by_code), "| 前日 raw/hfq 覆盖:", len(raw_prev), len(hfq_prev), flush=True)

df = ak.stock_zh_a_spot()
print("快照行数:", len(df), flush=True)

recs_raw, recs_hfq, skipped = [], [], []
factor_zero = 0
for _, r in df.iterrows():
    raw_code = str(r['代码']).strip()
    if not raw_code.startswith(('sh60', 'sz00', 'sz30')):
        continue
    code = raw_code[2:]
    eid = eid_by_code.get(code)
    if eid is None:
        skipped.append(code); continue
    try:
        o, h, l, c = float(r['今开']), float(r['最高']), float(r['最低']), float(r['最新价'])
        pc = float(r['昨收']); vol, amt = float(r['成交量']), float(r['成交额'])
    except Exception:
        skipped.append(code); continue
    if c <= 0 or o <= 0 or vol <= 0:
        skipped.append(code); continue
    if not (l - 1e-6 <= o <= h + 1e-6 and l - 1e-6 <= c <= h + 1e-6):
        skipped.append(code + ':ohlc'); continue
    chg = round((c / pc - 1) * 100, 4) if pc > 0 else 0.0
    rid = f"{eid}_{TARGET}"
    recs_raw.append((rid, eid, code, '', '1d', 'em', o, c, h, l, vol, amt, chg, 0.0, False, False, TS))
    rp, hp = raw_prev.get(eid), hfq_prev.get(eid)
    if not rp or not hp:
        factor_zero += 1
        f = 1.0
    else:
        f = hp / rp
    recs_hfq.append((rid, eid, code, '', '1d', 'em', o*f, c*f, h*f, l*f, vol, amt, chg, 0.0, False, False, TS))

COLS = """(id, entity_id, code, name, level, provider, open, close, high, low,
          volume, turnover, change_pct, turnover_rate, is_limit_up, is_limit_down, timestamp)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"""
raw_con.executemany("INSERT OR REPLACE INTO stock_1d_kdata " + COLS, recs_raw); raw_con.commit()
hfq_con.executemany("INSERT OR REPLACE INTO stock_1d_hfq_kdata " + COLS, recs_hfq); hfq_con.commit()
print("写入 raw %d 条 / hfq %d 条 / 跳过 %d（无前日因子 %d）" % (len(recs_raw), len(recs_hfq), len(skipped), factor_zero), flush=True)
for name, con, table in (('raw', raw_con, 'stock_1d_kdata'), ('hfq', hfq_con, 'stock_1d_hfq_kdata')):
    n = con.execute(f"SELECT COUNT(*) FROM {table} WHERE timestamp=?", (TS,)).fetchone()[0]
    mx = con.execute(f"SELECT MAX(timestamp) FROM {table}").fetchone()[0]
    print("  %s: 当日 %d 条 / 最新 %s" % (name, n, mx), flush=True)
raw_con.close(); hfq_con.close()
