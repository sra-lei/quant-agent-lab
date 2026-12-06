import os, sqlite3, json
import numpy as np, pandas as pd
HOME=os.path.expanduser('~')
KDB=f'{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db'
con=sqlite3.connect(KDB)
df=pd.read_sql_query("select code, timestamp, close, high, low, volume from stock_1d_hfq_kdata "
                     "where timestamp between '2026-11-14' and '2026-11-27 23:59:59'", con); con.close()
df['d']=df['timestamp'].str[:10]; df['code']=df['code'].astype(str).str.zfill(6)
df=df.drop_duplicates(['code','d'])
p=df.pivot_table(index='d',columns='code',values='close')
p=p.dropna(axis=1, how='any')
wk=[d for d in p.index if d>='2026-11-23']
first=p.loc[wk[0]]; last=p.loc[wk[-1]]
r=(last/first-1)
print('本周(11-23收盘→11-27收盘) 全市场：n=%d 中位=%+.2f%% 均值=%+.2f%% 涨/跌=%d/%d'%(
    len(r), r.median()*100, r.mean()*100, (r>0).sum(), (r<0).sum()))
print('分位: 10%%=%+.2f%% 25%%=%+.2f%% 75%%=%+.2f%% 90%%=%+.2f%%'%tuple(np.percentile(r,[10,25,75,90])*100))
# 逐日中位
df['ret1']=df['close']/df.groupby('code')['close'].shift(1)-1
for d in sorted(df['d'].unique()):
    if d<'2026-11-16': continue
    g=df[df['d']==d]
    print(f'  {d} 中位={g.ret1.median()*100:+6.2f}%  均={g.ret1.mean()*100:+6.2f}%  涨/跌={(g.ret1>0).sum()}/{(g.ret1<0).sum()}')
