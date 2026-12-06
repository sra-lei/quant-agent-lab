import sqlite3, os, warnings
warnings.filterwarnings('ignore')
db = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(db, timeout=30)
c = con.cursor()
for code in ['600519','000001','600036','300750','601318','000858','002415']:
    r = c.execute("select timestamp, open, high, low, close, volume from stock_1d_hfq_kdata where code=? order by timestamp desc limit 3", (code,)).fetchall()
    print(code, r)
con.close()
import akshare as ak
try:
    df = ak.stock_zh_index_spot_sina()
    m = df[df['代码'].isin(['sh000001','sz399001','sz399006','sh000300'])]
    print(m[['代码','名称','最新价','涨跌幅','昨收','成交额']].to_string())
except Exception as e:
    print('idx err', e)
