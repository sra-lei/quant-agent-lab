import os, json
import pandas as pd, numpy as np, sqlite3
exec(open(os.path.expanduser('~/zvt-home/wk_factor2.py')).read().split("# 力度高")[0])

def sp(x, y):
    m = pd.notna(x) & pd.notna(y)
    if m.sum() < 8: return np.nan, int(m.sum())
    return pd.Series(x[m]).rank().corr(pd.Series(y[m]).rank()), int(m.sum())

# 用 close 对齐口径重算（与 wk_factor2 后半一致）
KDB = os.path.join(os.path.expanduser('~'), 'zvt-home/data/em/em_stock_1d_hfq_kdata.db')
con = sqlite3.connect(KDB)
d2 = pd.read_sql_query("select code, timestamp, close from stock_1d_hfq_kdata where timestamp>='2026-09-20 00:00:00'", con)
con.close()
d2['d'] = d2['timestamp'].str[:10]
cl2 = d2.pivot_table(index='d', columns='code', values='close')
days2 = sorted(cl2.index)
def fwd(d, c, k):
    i = days2.index(d)
    if i + k >= len(days2): return np.nan
    c = str(c).zfill(6)
    if c not in cl2.columns: return np.nan
    a, b = cl2.at[days2[i], c], cl2.at[days2[i+k], c]
    return (b/a-1)*100 if pd.notna(a) and pd.notna(b) else np.nan
fdf['fwd5_cc'] = [fwd(r.date, r.code, 5) for r in fdf.itertuples()]
mk = {}
for d in fdf.date.unique():
    i = days2.index(d)
    if i+5 < len(days2):
        mk[d] = float((cl2.iloc[i+5]/cl2.iloc[i]-1).median()*100)
fdf['ex5_cc'] = fdf.fwd5_cc - fdf.date.map(mk)

print('== IC on ex5_cc ==')
for f in ['strength','vol_ratio','rps20','dist_ma20','pct_3d','amplitude']:
    per = [sp(g[f].values.astype(float), g.ex5_cc.values.astype(float)) for _, g in fdf.groupby('date')]
    p, n = sp(fdf[f].values.astype(float), fdf.ex5_cc.values.astype(float))
    print(f'{f:10s} pooled={p:+.3f} n={n} per_day={[round(x[0],2) for x in per]}')

print('\n== 力度三分（ex5_cc）==')
fdf['g3'] = pd.qcut(fdf.strength, 3, labels=['低','中','高'])
print(fdf.groupby('g3', observed=True).agg(n=('ex5_cc','size'), ex=('ex5_cc','mean'), fwd=('fwd5_cc','mean')).round(2).to_string())
print('\n== 量能三分（ex5_cc）==')
fdf['gv'] = pd.qcut(fdf.vol_ratio, 3, labels=['缩量','平量','放量'])
print(fdf.groupby('gv', observed=True).agg(n=('ex5_cc','size'), ex=('ex5_cc','mean')).round(2).to_string())
print('\n== RPS三分（ex5_cc）==')
fdf['gr'] = pd.qcut(fdf.rps20, 3, labels=['弱','中','强'])
print(fdf.groupby('gr', observed=True).agg(n=('ex5_cc','size'), ex=('ex5_cc','mean')).round(2).to_string())
print('\n== 振幅四分（ex5_cc）==')
fdf['ga'] = pd.qcut(fdf.amplitude, 4)
print(fdf.groupby('ga', observed=True).agg(n=('ex5_cc','size'), ex=('ex5_cc','mean')).round(2).to_string())
fdf[['date','code','fwd5_cc','ex5_cc']].to_csv(os.path.expanduser('~/zvt-home/wk_factor_rows.csv'), index=False)
