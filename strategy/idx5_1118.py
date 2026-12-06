#!/usr/bin/env python3
import warnings; warnings.filterwarnings('ignore')
import akshare as ak
for s, n in [('sh000001','上证'), ('sz399006','创业板')]:
    df = ak.stock_zh_index_daily(symbol=s).tail(7)
    print(n, " ".join("%s:%.2f(%+.2f%%)" % (str(d)[5:10], c, (c/p-1)*100)
          for d, c, p in zip(df['date'], df['close'], df['close'].shift(1)) if p == p))
