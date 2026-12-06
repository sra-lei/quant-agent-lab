import warnings; warnings.filterwarnings('ignore')
import akshare as ak, pandas as pd

# 上证指数
try:
    idx = ak.stock_zh_index_spot_sina()
    r = idx[idx['代码'].astype(str).str.contains('000001')]
    print(r[['代码','名称','最新价','昨收','成交额']].to_string())
except Exception as e:
    print("sina ERR", e)

# 上证日线 MA
try:
    d = ak.stock_zh_index_daily(symbol='sh000001')
    d = d.tail(70)
    cl = list(d['close'])
    spot = idx[idx['代码']=='sh000001']
    if len(spot):
        today = float(spot.iloc[0]['最新价'])
        if abs(cl[-1]-today) > 1e-6:
            cl.append(today)
    print("上证 收盘", cl[-1], "MA20", round(sum(cl[-20:])/20,2), "MA60", round(sum(cl[-60:])/60,2),
          "位置", "上" if cl[-1] > sum(cl[-20:])/20 else "下", "/", "上" if cl[-1] > sum(cl[-60:])/60 else "下")
    print("最近5日:", [round(x,2) for x in cl[-5:]])
except Exception as e:
    print("idx hist ERR", e)

# 板块：同花顺二级行业当日涨幅
try:
    ths = ak.stock_board_industry_summary_ths()
    print("\nTHS 行数", len(ths), list(ths.columns))
    c = '涨跌幅' if '涨跌幅' in ths.columns else ths.columns[2]
    ths[c] = pd.to_numeric(ths[c], errors='coerce')
    print("\n-- 涨幅前8 --")
    print(ths.sort_values(c, ascending=False).head(8)[[ths.columns[1], c]].to_string(index=False))
    print("\n-- 跌幅前5 --")
    print(ths.sort_values(c).head(5)[[ths.columns[1], c]].to_string(index=False))
except Exception as e:
    print("THS ERR", e)
