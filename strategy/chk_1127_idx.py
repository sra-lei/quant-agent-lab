import akshare as ak
import pandas as pd
def show(df, name):
    print('==', name)
    try:
        print(df.to_string()[:1500])
    except Exception as e:
        print(df.head())
try:
    idx = ak.stock_zh_index_spot_sina()
    keep = idx[idx['代码'].isin(['sh000001','sz399001','sz399006','sh000300','sh000905','sh000852'])]
    print(keep[['代码','名称','最新价','昨收','涨跌幅','成交额']].to_string())
except Exception as e:
    print('index spot err:', e)
try:
    sp = ak.stock_zh_a_spot()
    print('spot rows:', len(sp))
    print(sp.columns.tolist())
    sp['chg'] = (sp['最新价']/sp['昨收']-1)*100
    print(sp['chg'].describe())
    print(sp.sort_values('chg', ascending=False)[['代码','名称','最新价','昨收','chg','成交额']].head(8).to_string())
except Exception as e:
    print('spot err:', e)
