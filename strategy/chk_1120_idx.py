import akshare as ak
try:
    df = ak.stock_zh_index_spot_sina()
    cols = list(df.columns)
    print(cols)
    for code in ['sh000001','sz399001','sz399006','sh000688','sh000016']:
        r = df[df['代码'] == code]
        if len(r):
            print(r[['代码','名称','最新价','涨跌幅','昨收','成交额']].to_string(index=False))
except Exception as e:
    print('sina idx spot ERR', type(e).__name__, e)
