#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""W48 因子有效性：信号池 5日/10日 前瞻收益 vs 因子（力度/量能/RPS20/距MA20/振幅/3日涨幅）。只读库。"""
import os, json, sqlite3
import numpy as np
import pandas as pd

HOME = os.path.expanduser('~')
KDB = f'{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db'
SDB = f'{HOME}/zvt-home/trade_signals.db'
OUT = f'{HOME}/zvt-home/wk48_ic.json'

START, END = '2026-08-01', '2026-11-27'
con = sqlite3.connect(KDB)
df = pd.read_sql_query(
    "select code, timestamp, open, close, high, low, volume from stock_1d_hfq_kdata "
    "where timestamp>=? and timestamp<=?", con, params=(START, END + ' 23:59:59'))
con.close()
df['d'] = df['timestamp'].str[:10]
df['code'] = df['code'].astype(str).str.zfill(6)
df = df.drop_duplicates(['code', 'd']).sort_values(['code', 'd']).reset_index(drop=True)
days = sorted(df['d'].unique())

df['ret1'] = df['close'] / df.groupby('code')['close'].shift(1) - 1
mkt = df.groupby('d')['ret1'].median()

cl = df.pivot_table(index='d', columns='code', values='close').reindex(days)
op = df.pivot_table(index='d', columns='code', values='open').reindex(days)
hi = df.pivot_table(index='d', columns='code', values='high').reindex(days)
lo = df.pivot_table(index='d', columns='code', values='low').reindex(days)
vo = df.pivot_table(index='d', columns='code', values='volume').reindex(days)

def idx(d): return days.index(d)
def cum_mkt(a, b):
    seg = mkt[(mkt.index > a) & (mkt.index <= b)]
    return float((1 + seg).prod() - 1) if len(seg) else np.nan

# ---------- 信号池 ----------
scon = sqlite3.connect(SDB)
sig = pd.read_sql_query(
    "select trade_date, stock_code, stock_name, strength, pct_3d, amplitude, ma5, ma20, current_price "
    "from daily_signals where trade_date between '2026-11-11' and '2026-11-20'", scon)
scon.close()
sig['stock_code'] = sig['stock_code'].astype(str).str.zfill(6)
sig = sig.drop_duplicates(['trade_date', 'stock_code'])
print('信号池 n=%d' % len(sig), sig.groupby('trade_date').size().to_dict())

# RPS20 / RPS60：全市场分位
rps20, rps60 = {}, {}
for d in sig['trade_date'].unique():
    i = idx(d)
    if i >= 20:
        r = (cl.iloc[i] / cl.iloc[i - 20] - 1).replace([np.inf, -np.inf], np.nan).dropna()
        rps20[d] = (r.rank(pct=True) * 100).to_dict()
    if i >= 60:
        r = (cl.iloc[i] / cl.iloc[i - 60] - 1).replace([np.inf, -np.inf], np.nan).dropna()
        rps60[d] = (r.rank(pct=True) * 100).to_dict()

def build(h):
    fr = []
    for _, s in sig.iterrows():
        d, c = s['trade_date'], s['stock_code']
        i = idx(d)
        if c not in cl.columns or i + h >= len(days): continue
        nxt = days[i + 1]
        o = op.at[nxt, c]
        cx = cl.at[days[i + h], c]
        if pd.isna(o) or pd.isna(cx): continue
        win = days[i + 1:i + h + 1]
        hv = [hi.at[x, c] for x in win if pd.notna(hi.at[x, c])]
        lv = [lo.at[x, c] for x in win if pd.notna(lo.at[x, c])]
        volr = np.nan
        if i >= 5:
            base = [vo.at[days[j], c] for j in range(i - 5, i) if pd.notna(vo.at[days[j], c])]
            vt = vo.at[d, c]
            if base and pd.notna(vt) and np.mean(base) > 0: volr = float(vt / np.mean(base))
        r20 = rps20.get(d, {}).get(c, np.nan)
        r60 = rps60.get(d, {}).get(c, np.nan)
        ma20 = s['ma20']
        fr.append(dict(date=d, code=c, name=s['stock_name'], strength=s['strength'],
                       pct3d=s['pct_3d'], amp=s['amplitude'], volr=volr, rps20=r20, rps60=r60,
                       dist_ma20=(s['current_price'] / ma20 - 1) * 100 if ma20 else np.nan,
                       ret=(cx / o - 1) * 100,
                       mfe=(max(hv) / o - 1) * 100 if hv else np.nan,
                       mae=(min(lv) / o - 1) * 100 if lv else np.nan,
                       mkt=cum_mkt(d, days[i + h]) * 100,
                       end=days[i + h]))
    f = pd.DataFrame(fr)
    f['ex'] = f['ret'] - f['mkt']
    return f

def sp(x, y):
    m = pd.notna(x) & pd.notna(y)
    if m.sum() < 8: return np.nan, int(m.sum())
    return float(pd.Series(np.asarray(x)[m]).rank().corr(pd.Series(np.asarray(y)[m]).rank())), int(m.sum())

def report(f, tag):
    print(f'\n########## {tag}  n={len(f)} ##########')
    print('基准: ret mean=%+.2f%% median=%+.2f%%  mkt mean=%+.2f%%  ex mean=%+.2f%% 胜率(绝对)=%.0f%% 胜率(超额)=%.0f%%' % (
        f.ret.mean(), f.ret.median(), f.mkt.mean(), f.ex.mean(), 100 * (f.ret > 0).mean(), 100 * (f.ex > 0).mean()))
    print('分信号日:')
    for d, g in f.groupby('date'):
        print(f'  {d} n={len(g):3d} 窗口至{g.end.iloc[0]} ret={g.ret.mean():+6.2f}% ex={g.ex.mean():+6.2f}% 胜(超额)={100*(g.ex>0).mean():3.0f}%')
    feats = ['strength', 'volr', 'rps20', 'rps60', 'dist_ma20', 'pct3d', 'amp']
    print(f'{"因子":10s} {"IC(ex)":>8s} {"IC(ret)":>8s} {"逐日IC(ex)":>28s}  分组超额(pp)')
    tab = {}
    for ft in feats:
        pool, n = sp(f[ft].values.astype(float), f['ex'].values.astype(float))
        pool_r, _ = sp(f[ft].values.astype(float), f['ret'].values.astype(float))
        per = []
        for d, g in f.groupby('date'):
            ic, nn = sp(g[ft].values.astype(float), g['ex'].values.astype(float))
            if pd.notna(ic): per.append(ic)
        try:
            q = pd.qcut(f[ft], 3, labels=['低', '中', '高'], duplicates='drop')
            grp = f.groupby(q, observed=True)['ex'].agg(['size', 'mean'])
            gs = ' / '.join(f'{lab}:{row["mean"]:+.2f}({int(row["size"])})' for lab, row in grp.iterrows())
        except Exception:
            gs = 'n/a'
        tab[ft] = dict(ic_ex=pool, ic_ret=pool_r, n=n, mean_ic=float(np.mean(per)) if per else np.nan, per_day=per)
        print(f'{ft:10s} {pool:+8.3f} {pool_r:+8.3f} {str([round(x,2) for x in per]):>28s}  {gs}')
    return tab

f5 = build(5)
tab5 = report(f5, '5日窗（11-11~11-20 信号，窗口截至 11-18~11-27）')

# 分行情段：窗口完全落在杀跌段 vs 含 11-27 反包
f5['V'] = f5['end'] >= '2026-11-25'
tabA = report(f5[~f5['V']], '5日窗-杀跌段（窗口截至 11-18~11-24，不含反包）')
tabB = report(f5[f5['V']], '5日窗-含反包（窗口截至 11-25~11-27）')

f10 = build(10)
tab10 = report(f10, '10日窗（11-11~11-13 信号，窗口截至 11-25~11-27，覆盖完整下跌→反包）')

# 力度/量能 五分组（10日）
print('\n=== 10日窗 五分组（合并）')
for ft in ['strength', 'volr', 'rps20', 'amp', 'dist_ma20']:
    q = pd.qcut(f10[ft], 5, duplicates='drop')
    g = f10.groupby(q, observed=True).agg(n=('ret', 'size'), ret=('ret', 'mean'), ex=('ex', 'mean'), mfe=('mfe', 'mean'), mae=('mae', 'mean'))
    print(f'-- {ft}')
    print(g.round(2).to_string())

# 极值观察：力度 top10 vs bottom10（5日窗含反包段）
print('\n=== 本周参考：5日窗含反包段 力度 top/bottom 5')
sub = f5[f5['V']].dropna(subset=['strength'])
print(sub.nlargest(5, 'strength')[['date', 'code', 'name', 'strength', 'volr', 'rps20', 'ret', 'ex']].round(2).to_string(index=False))
print(sub.nsmallest(5, 'strength')[['date', 'code', 'name', 'strength', 'volr', 'rps20', 'ret', 'ex']].round(2).to_string(index=False))

out = dict(tab5=tab5, tabA=tabA, tabB=tabB, tab10=tab10,
           rows5=f5.round(3).to_dict('records'), rows10=f10.round(3).to_dict('records'))
with open(OUT, 'w') as fh: json.dump(out, fh, ensure_ascii=False, indent=1, default=str)
print('\nsaved', OUT)
