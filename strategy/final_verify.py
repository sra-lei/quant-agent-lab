import warnings; warnings.filterwarnings('ignore')
import os, sqlite3
from zvt.domain import Stock1dHfqKdata, Stock

db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
conn = sqlite3.connect(db)
total = conn.execute("SELECT COUNT(*) FROM stock_1d_hfq_kdata").fetchone()[0]
stocks = conn.execute("SELECT COUNT(DISTINCT entity_id) FROM stock_1d_hfq_kdata").fetchone()[0]
first = conn.execute("SELECT MIN(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
last = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
conn.close()

s = Stock.query_data(provider='em', limit=3)
k = Stock1dHfqKdata.query_data(provider='em', entity_id='stock_sh_600519', limit=3)
ok = "✅ 正常" if s is not None and len(s) > 0 and k is not None and len(k) > 0 else "❌ 异常"

print(f"股票池: {stocks}只")
print(f"K线条数: {total:,}")
print(f"时间范围: {first} ~ {last}")
print(f"zvt读取: {ok}")
print()
if s is not None and len(s) > 0:
    print("前3只:", s[['entity_id','code','name']].to_string(index=False))
if k is not None and len(k) > 0:
    print("茅台最新:", k[['timestamp','close']].to_string(index=False))
