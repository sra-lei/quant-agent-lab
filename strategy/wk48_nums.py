import os, json, sqlite3
import numpy as np, pandas as pd
HOME=os.path.expanduser('~')
# 1) 力度三分位边界 + 分组
d5=json.load(open(f'{HOME}/zvt-home/wk48_ic.json'))
for k in ['tab5','tab10']:
    pass
f5=pd.DataFrame(d5['rows5']); f10=pd.DataFrame(d5['rows10'])
for nm,f in [('5d',f5),('10d',f10)]:
    q=pd.qcut(f['strength'],3)
    b=[round(float(i.right),4) for i in q.cat.categories]
    print(nm,'strength三分位上界',b)
    print('  力度分位点', [round(float(f['strength'].quantile(p)),4) for p in (0.1,0.25,0.33,0.5,0.67)])

# 2) 本周候选：未成交组 vs 成交组 期末涨幅
w=pd.DataFrame(json.load(open(f'{HOME}/zvt-home/weekly_2026W48.json'))['week'])
w['end_dist']=pd.to_numeric(w['end_dist'],errors='coerce')
w['rule_ret']=pd.to_numeric(w['rule_ret'],errors='coerce')
nf=w[w['status']=='未触发']; fi=w[w['status']=='已触发']
print('\n未触发 n=%d 期末距买点 mean=%+.2f%% median=%+.2f%%'%(len(nf),nf['end_dist'].mean(),nf['end_dist'].median()))
print('已触发 n=%d 纪律收益 mean=%+.2f%% 期末距买点 mean=%+.2f%%'%(len(fi),fi['rule_ret'].mean(),fi['end_dist'].mean()))
print('未触发明细:'); print(nf[['sig','code','name','struct','strength','end_dist']].round(2).to_string(index=False))
print('已触发明细:'); print(fi[['sig','code','name','struct','strength','rule_ret','hold_to_end','end_dist']].round(2).to_string(index=False))
print('\n结构分布:', w['struct'].value_counts().to_dict())

# 3) 替代出场：buy*0.98 硬止损（收盘口径） vs 收盘<buy
KDB=f'{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db'
con=sqlite3.connect(KDB)
days=[r[0] for r in con.execute("select distinct substr(timestamp,1,10) from stock_1d_hfq_kdata where timestamp>='2026-11-20' order by 1")]
def series(code):
    return {r[0]:(r[1],r[2]) for r in con.execute("select substr(timestamp,1,10),close,low from stock_1d_hfq_kdata where code=? and timestamp>='2026-11-20' order by timestamp",(code,))}
alt=[]
for _,r in fi.iterrows():
    s=series(r['code']); buy=r['buy']; fill=r['fill_day']
    fwd=[d for d in days if d>=fill]
    exA=exB=None
    for d in fwd:
        c=s[d][0]
        if exA is None and c<buy: exA=(d,(c/buy-1)*100)
        if exB is None and c<buy*0.98: exB=(d,(c/buy*0.98-1)*100)
    lastc=s[days[-1]][0]
    retA=exA[1] if exA else (lastc/buy-1)*100
    retB=exB[1] if exB else (lastc/buy-1)*100
    alt.append(dict(code=r['code'],name=r['name'],buy=buy,close_rule=round(retA,2),
                    hard098=round(retB,2),diff=round(retB-retA,2),
                    note=''))
    print(' %-8s buy=%.2f  收盘<买点出=%+.2f%%  buy*0.98出=%+.2f%%  差=%+.2fpp'%(r['code'],buy,retA,retB,retB-retA))
print('均值: 收盘口径=%+.2f%%  0.98口径=%+.2f%%'%(np.mean([a['close_rule'] for a in alt]),np.mean([a['hard098'] for a in alt])))
con.close()
