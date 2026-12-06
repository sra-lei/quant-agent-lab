import warnings; warnings.filterwarnings('ignore')
import os, sqlite3

# 1) 指数（新浪快照，含当日）
try:
    import akshare as ak
    df = ak.stock_zh_index_spot_sina()
    for sym, nm in [('sh000001', '上证指数'), ('sz399001', '深证成指'), ('sz399006', '创业板指')]:
        r = df[df['代码'] == sym]
        if len(r):
            r = r.iloc[0]
            print("%s %s 最新%.2f 昨收%.2f 涨跌%+.2f%% 成交额%.0f亿"
                  % (sym, nm, float(r['最新价']), float(r['昨收']),
                     (float(r['最新价']) / float(r['昨收']) - 1) * 100, float(r['成交额']) / 1e8))
except Exception as e:
    print("INDEX_FAIL", repr(e)[:150])

# 2) 候选票量能与均线
KD = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(KD)
for code in ['600258', '600312', '300983', '600801']:
    rows = con.execute("""select substr(timestamp,1,10), open, close, high, low, volume
                          from stock_1d_hfq_kdata where code=? order by timestamp desc limit 25""",
                       (code,)).fetchall()
    rows = list(reversed(rows))
    closes = [r[2] for r in rows]
    vols = [r[5] for r in rows]
    ma5 = sum(closes[-5:]) / 5
    ma10 = sum(closes[-10:]) / 10
    ma20 = sum(closes[-20:]) / 20
    v5 = sum(vols[-6:-1]) / 5
    print("%s 收%.2f MA5 %.2f MA10 %.2f MA20 %.2f | 量比(vs前5日均) %.2f | 20日高%.2f 20日低%.2f | 距MA20 %+.1f%%"
          % (code, closes[-1], ma5, ma10, ma20, vols[-1] / v5,
             max(r[3] for r in rows), min(r[4] for r in rows), (closes[-1] / ma20 - 1) * 100))
con.close()
