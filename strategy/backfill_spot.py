#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用新浪快照（ak.stock_zh_a_spot）补当日 K 线。
东财 stock_zh_a_hist 在批量拉取后被 IP 限流（RemoteDisconnected），改用新浪全市场快照：
快照含 今开/最高/最低/最新价(=收盘)/成交量(股)/成交额(元)，与库内口径一致。
"""
import warnings; warnings.filterwarnings('ignore')
import os, sqlite3, sys
from datetime import datetime
import akshare as ak

TARGET = sys.argv[1] if len(sys.argv) > 1 else datetime.now().strftime('%Y%m%d')
DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
TS = f"{TARGET[:4]}-{TARGET[4:6]}-{TARGET[6:8]} 00:00:00"

con = sqlite3.connect(DB, timeout=60)
con.execute("PRAGMA journal_mode=WAL")
known = {r[0]: r[1] for r in con.execute("SELECT code, entity_id FROM stock_1d_hfq_kdata").fetchall()}
print("库内股票数:", len(known), flush=True)

df = ak.stock_zh_a_spot()
print("快照行数:", len(df), flush=True)

recs = []
skipped = []
for _, r in df.iterrows():
    raw = str(r['代码']).strip()
    if not raw.startswith(('sh60', 'sz00', 'sz30')):
        continue
    code = raw[2:]
    eid = known.get(code)
    if eid is None:
        skipped.append(code)
        continue
    try:
        o, h, l, c = float(r['今开']), float(r['最高']), float(r['最低']), float(r['最新价'])
        pc = float(r['昨收'])
        vol, amt = float(r['成交量']), float(r['成交额'])
    except Exception:
        skipped.append(code); continue
    if c <= 0 or o <= 0 or vol <= 0:
        skipped.append(code)          # 停牌/无成交
        continue
    recs.append((f"{eid}_{TARGET}", eid, code, '', '1d', 'em',
                 o, c, h, l, vol, amt, 0.0, 0.0, False, False, TS))

print("待写入:", len(recs), "跳过:", len(skipped), flush=True)
con.executemany("""INSERT OR REPLACE INTO stock_1d_hfq_kdata
    (id, entity_id, code, name, level, provider, open, close, high, low,
     volume, turnover, change_pct, turnover_rate, is_limit_up, is_limit_down, timestamp)
    VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", recs)
con.commit()
n_today = con.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata WHERE timestamp=?", (TS,)).fetchone()[0]
mx = con.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
tot = con.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata").fetchone()[0]
con.close()
print("写入完成: 当日 %d 条 / 最新日期 %s / 总行数 %d" % (n_today, mx, tot), flush=True)
