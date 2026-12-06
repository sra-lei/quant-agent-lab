#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""振幅/力度 IC 的行情段检验：用 2026-07 起全部 31 个信号日，因子全部从K线自算。"""
import os, json, sqlite3
import numpy as np, pandas as pd
HOME = os.path.expanduser('~')
KDB = f'{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db'
SDB = f'{HOME}/zvt-home/trade_signals.db'

con = sqlite3.connect(KDB)
df = pd.read_sql_query("select code, timestamp, open, close, high, low, volume from stock_1d_hfq_kdata "
                       "where timestamp>='2026-04-01'", con)
con.close()
df['d'] = df['timestamp'].str[:10]; df['code'] = df['code'].astype(str).str.zfill(6)
df = df.drop_duplicates(['code','d']).sort_values(['code','d'])
days = sorted(df['d'].unique())
df['ret1'] = df['close']/df.groupby('code')['close'].shift(1) - 1
mkt = df.groupby('d')['ret1'].median()
cl = df.pivot_table(index='d', columns='code', values='close').reindex(days)
op = df.pivot_table(index='d', columns='code', values='open').reindex(days)
hi = df.pivot_table(index='d', columns='code', values='high').reindex(days)
lo = df.pivot_table(index='d', columns='code', values='low').reindex(days)
vo = df.pivot_table(index='d', columns='code', values='volume').reindex(days)
ma20 = cl.rolling(20).mean()

s = sqlite3.connect(SDB)
sig = pd.read_sql_query("select trade_date, stock_code, stock_name, strength from daily_signals", s)
s.close()
sig['stock_code'] = sig['stock_code'].astype(str).str.zfill(6)
sig = sig.drop_duplicates(['trade_date','stock_code'])
print('信号总数', len(sig), '日期数', sig.trade_date.nunique())

H = 5
fr = []
for _, r in sig.iterrows():
    d, c, st = r['trade_date'], r['stock_code'], r['strength']
    if d not in cl.index or c not in cl.columns: continue
    i = days.index(d)
    if i < 21 or i + H >= len(days): continue
    nxt = days[i+1]; o = op.at[nxt, c]
    if pd.isna(o): continue
    win = days[i+1:i+H+1]
    cx = cl.at[win[-1], c]
    if pd.isna(cx): continue
    amps = [(hi.at[days[j],c]-lo.at[days[j],c])/lo.at[days[j],c] for j in range(i-9,i+1)
            if pd.notna(hi.at[days[j],c]) and pd.notna(lo.at[days[j],c]) and lo.at[days[j],c]>0]
    base = [vo.at[days[j],c] for j in range(i-5,i) if pd.notna(vo.at[days[j],c])]
    m20 = ma20.at[d, c]
    seg = mkt[(mkt.index>d)&(mkt.index<=win[-1])]
    mret = float((1+seg).prod()-1) if len(seg) else np.nan
    fr.append(dict(date=d, code=c, name=r['stock_name'], strength=st,
                   amp=np.mean(amps)*100 if len(amps)>=8 else np.nan,
                   volr=(vo.at[d,c]/np.mean(base)) if base and pd.notna(vo.at[d,c]) else np.nan,
                   dist_ma20=(cl.at[d,c]/m20-1)*100 if pd.notna(m20) else np.nan,
                   ret=(cx/o-1)*100, mkt=mret*100, ret1d=(cl.at[d,c]/cl.at[days[i-1],c]-1)*100))
f = pd.DataFrame(fr); f['ex'] = f['ret']-f['mkt']
f['regime'] = np.where(f['mkt']>0, '涨窗', '跌窗')
print('样本 n=%d  日期数=%d' % (len(f), f.date.nunique()))
print(f.groupby('regime').agg(n=('ret','size'), ret=('ret','mean'), ex=('ex','mean'), days=('date','nunique')).round(2).to_string())
print('全样本: ret %+.2f%% ex %+.2f%% 超额胜率 %.0f%%' % (f.ret.mean(), f.ex.mean(), 100*(f.ex>0).mean()))

def sp(x,y):
    m = pd.notna(x)&pd.notna(y)
    if m.sum()<10: return np.nan,int(m.sum())
    return float(pd.Series(np.asarray(x)[m]).rank().corr(pd.Series(np.asarray(y)[m]).rank())), int(m.sum())

print('\n因子 IC(ex)，分行情窗')
print(f'{"因子":9s} {"全样本":>16s} {"涨窗":>16s} {"跌窗":>16s}')
tab={}
for ft in ['strength','amp','volr','dist_ma20','ret1d']:
    line=[]
    for lab, g in [('all',f),('up',f[f.regime=='涨窗']),('dn',f[f.regime=='跌窗'])]:
        ic,n = sp(g[ft].values.astype(float), g['ex'].values.astype(float))
        line.append((ic,n))
    tab[ft]={k:dict(ic=v[0],n=v[1]) for k,v in zip(['all','up','dn'],line)}
    print(f'{ft:9s} ' + ' '.join(f'{v[0]:+7.3f}(n={v[1]:3d})' for v in line))

print('\n分组（三分位）超额，按行情窗')
for lab, g in [('全样本',f),('涨窗',f[f.regime=='涨窗']),('跌窗',f[f.regime=='跌窗'])]:
    print('--',lab)
    for ft in ['strength','amp','volr']:
        try:
            q=pd.qcut(g[ft],3,labels=['低','中','高'])
            gg=g.groupby(q,observed=True).agg(n=('ex','size'),ex=('ex','mean'),ret=('ret','mean'))
            print(f'  {ft:9s} ' + ' | '.join(f'{i}:{r.ex:+.2f}pp(n={int(r.n)})' for i,r in gg.iterrows()))
        except Exception as e: print('  ',ft,'skip',e)

# 振幅五分组（全样本）
print('\n振幅五分组（全样本）')
q=pd.qcut(f['amp'],5)
print(f.groupby(q,observed=True).agg(n=('ex','size'),ret=('ret','mean'),ex=('ex','mean')).round(2).to_string())
with open(f'{HOME}/zvt-home/wk48_regime.json','w') as fh:
    json.dump(dict(tab=tab, rows=f.round(3).to_dict('records')), fh, ensure_ascii=False, indent=1, default=str)
