#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""周度复盘：本周信号跟踪 + 因子有效性（5日窗）。只读库，不写库。"""
import os, json, sqlite3
import numpy as np
import pandas as pd

HOME = os.path.expanduser('~')
KDB = os.path.join(HOME, 'zvt-home/data/em/em_stock_1d_hfq_kdata.db')
MDB = os.path.join(HOME, 'zvt-home/data/em/em_stock_meta.db')
SDB = os.path.join(HOME, 'zvt-home/trade_signals.db')
OUT = os.path.join(HOME, 'zvt-home/weekly_2026W47.json')

START = '2026-09-20'
END = '2026-11-20'

# ---------- 1. 行情 ----------
con = sqlite3.connect(KDB)
df = pd.read_sql_query(
    "select entity_id, code, timestamp, open, close, high, low, volume, turnover "
    "from stock_1d_hfq_kdata where timestamp>=? and timestamp<=?",
    con, params=(START, END + ' 23:59:59'))
con.close()
df['d'] = df['timestamp'].str[:10]
df = df.sort_values(['code', 'd']).reset_index(drop=True)
days = sorted(df['d'].unique())
print('交易日数', len(days), days[-6:])

# 每日等权市场收益（中位数）
mkt = df.groupby('d')['close'].apply(lambda s: s.median())  # placeholder
prev_close = df.groupby('code')['close'].shift(1)
df['ret1'] = df['close'] / prev_close - 1
mkt_ret = df.groupby('d')['ret1'].median()
mkt_ret = mkt_ret.dropna()

# 行业映射
mcon = sqlite3.connect(MDB)
ind = pd.read_sql_query("select code, industry from stock_industry", mcon)
mcon.close()
ind['code'] = ind['code'].astype(str).str.zfill(6)
df = df.merge(ind, on='code', how='left')
ind_ret = df.groupby(['d', 'industry'])['ret1'].median().reset_index()

# 宽表
cl = df.pivot_table(index='d', columns='code', values='close')
op = df.pivot_table(index='d', columns='code', values='open')
hi = df.pivot_table(index='d', columns='code', values='high')
lo = df.pivot_table(index='d', columns='code', values='low')
vo = df.pivot_table(index='d', columns='code', values='volume')
cl = cl.reindex(days); op = op.reindex(days); hi = hi.reindex(days); lo = lo.reindex(days); vo = vo.reindex(days)

def idx(d): return days.index(d)
def cum_mkt(a, b):
    seg = mkt_ret.loc[(mkt_ret.index > a) & (mkt_ret.index <= b)]
    return float((1 + seg).prod() - 1) if len(seg) else 0.0
def cum_ind(name, a, b):
    sub = ind_ret[(ind_ret['industry'] == name) & (ind_ret['d'] > a) & (ind_ret['d'] <= b)]
    return float((1 + sub['ret1']).prod() - 1) if len(sub) else float('nan')

# ---------- 2. 本周信号（来自已发布报告，权威口径） ----------
W = [
 dict(sig_date='2026-11-17', code='301178', name='天亿马',  strength=0.0547, buy=33.88, struct='二买',   trig='2026-11-16', sig_close=36.38, ind='计算机'),
 dict(sig_date='2026-11-17', code='300983', name='尤安设计', strength=0.0495, buy=34.55, struct='二买',   trig='2026-11-16', sig_close=35.16, ind='建筑装饰'),
 dict(sig_date='2026-11-18', code='600408', name='安泰集团', strength=0.1032, buy=3.38,  struct='一买底', trig='2026-11-17', sig_close=3.71,  ind='煤炭'),
 dict(sig_date='2026-11-19', code='600258', name='首旅酒店', strength=0.0355, buy=12.53, struct='一买底', trig='2026-11-12', sig_close=13.52, ind='社会服务'),
 dict(sig_date='2026-11-19', code='600312', name='平高电气', strength=0.0208, buy=20.44, struct='一买底', trig='2026-11-12', sig_close=22.29, ind='电力设备'),
 dict(sig_date='2026-11-20', code='600301', name='华锡有色', strength=0.0250, buy=43.03, struct='一买底', trig='2026-11-16', sig_close=44.45, ind='有色金属'),
 dict(sig_date='2026-11-20', code='601083', name='锦江航运', strength=0.0247, buy=13.34, struct='类二买', trig='2026-11-17', sig_close=14.22, ind='交通运输'),
 dict(sig_date='2026-11-20', code='002452', name='长高电气', strength=0.0195, buy=9.34,  struct='一买底', trig='2026-11-13', sig_close=10.27, ind='电力设备'),
]

rows = []
for s in W:
    c = s['code']
    if c not in cl.columns:
        rows.append(dict(**s, status='无数据')); continue
    i0 = idx(s['sig_date'])
    fwd_days = days[i0+1:]
    entry = s['buy']
    filled = False; fill_day = None
    for d in fwd_days:
        lv = lo.at[d, c]
        if pd.notna(lv) and lv <= entry * 1.01:
            filled = True; fill_day = d; break
    rec = dict(s, horizon_days=len(fwd_days))
    if filled:
        after = days[idx(fill_day):]
        cv = [(d, cl.at[d, c]) for d in after if pd.notna(cl.at[d, c])]
        # 纪律口径：收盘 < 二买点 当日出；否则持到期末
        exit_d = None; exit_px = None
        for d, v in cv:
            if v < entry:
                exit_d, exit_px = d, float(v); break
        if exit_d is None and cv:
            exit_d, exit_px = cv[-1][0], float(cv[-1][1])
        hold_days = [d for d in after if exit_d is None or d <= exit_d]
        # MFE/MAE 从入场次日算（入场当日盘中高点不可得，避免高估 MFE）
        post = [d for d in hold_days if d > fill_day]
        hv = [hi.at[d, c] for d in post if pd.notna(hi.at[d, c])]
        lvv = [lo.at[d, c] for d in hold_days if pd.notna(lo.at[d, c])]
        rec.update(status='已触发', fill_day=fill_day,
                   rule_exit_day=exit_d,
                   rule_ret=(exit_px/entry-1)*100,
                   broke=exit_d is not None and exit_px < entry,
                   broke_day=exit_d if (exit_d and exit_px < entry) else None,
                   mfe=(max(hv)/entry-1)*100 if hv else None,
                   mae=(min(lvv)/entry-1)*100 if lvv else None,
                   hold_to_end_ret=(cv[-1][1]/entry-1)*100 if cv else None,
                   last_day=hold_days[-1])
    else:
        rec.update(status='未触发（收盘未回踩买点）' if s['sig_date'] != '2026-11-20' else '待观察（当日出信号）',
                   mfe=None, mae=None, rule_ret=None, hold_to_end_ret=None, broke=None, broke_day=None,
                   rule_exit_day=None, last_day=None)
    # 若 T+1 开盘直接买
    if fwd_days:
        nxt = fwd_days[0]
        o = op.at[nxt, c]
        rec['direct_entry_open'] = float(o) if pd.notna(o) else None
        rec['direct_ret_end'] = (float(cl.at[days[-1], c])/o-1)*100 if pd.notna(o) and pd.notna(cl.at[days[-1], c]) else None
        rec['direct_mfe'] = (max([hi.at[d,c] for d in fwd_days if pd.notna(hi.at[d,c])])/o-1)*100 if pd.notna(o) else None
        rec['direct_mae'] = (min([lo.at[d,c] for d in fwd_days if pd.notna(lo.at[d,c])])/o-1)*100 if pd.notna(o) else None
        rec['direct_mkt'] = cum_mkt(s['sig_date'], days[-1])*100
        rec['direct_excess'] = (rec['direct_ret_end'] - rec['direct_mkt']) if rec['direct_ret_end'] is not None else None
    else:
        rec.update(direct_entry_open=None, direct_ret_end=None, direct_mfe=None, direct_mae=None)
    rows.append(rec)

wk = pd.DataFrame(rows)
print('\n=== 本周候选跟踪（n=%d）' % len(wk))
print(wk[['sig_date','code','name','struct','buy','sig_close','status','fill_day','rule_exit_day','rule_ret','mfe','mae','hold_to_end_ret','broke','direct_ret_end','direct_excess']].to_string(index=False))

# 归因：失败 = 触发后按纪律亏损出场
fail = wk[(wk['status'] == '已触发') & (wk['rule_ret'] < 0)]
att = []
for _, r in fail.iterrows():
    a, b = r['sig_date'], r['last_day']
    mr = cum_mkt(a, b) * 100
    sr = cum_ind(r['ind'], a, b) * 100
    lab = []
    if r['struct'] == '一买底':
        lab.append('结构误判（一买底当二买报）')
    if pd.notna(sr) and pd.notna(mr) and sr <= mr - 1.0:
        lab.append('板块拖累')
    if pd.notna(mr) and mr <= -1.0:
        lab.append('大盘拖累')
    if not lab:
        lab.append('个股自身（无板块/大盘解释）')
    att.append(dict(code=r['code'], name=r['name'], struct=r['struct'], rule_ret=r['rule_ret'],
                    mkt=mr, sec=sr, labels='+'.join(lab)))
print('\n=== 失效归因（纪律口径亏损单）')
for a in att: print({k: (round(v, 2) if isinstance(v, float) else v) for k, v in a.items()})

# ---------- 3. 因子有效性：11-11 / 11-12 / 11-13 三批信号，5日窗 ----------
scon = sqlite3.connect(SDB)
sig = pd.read_sql_query(
    "select trade_date, stock_code, stock_name, strength, pct_3d, amplitude, ma5, ma20, current_price "
    "from daily_signals where trade_date in ('2026-11-11','2026-11-12','2026-11-13')", scon)
scon.close()
print('\n样本信号数', len(sig), sig.groupby('trade_date').size().to_dict())

# RPS20：全市场20日收益分位
rps = {}
for d in ['2026-11-11', '2026-11-12', '2026-11-13']:
    i = idx(d)
    if i < 20: continue
    cur = cl.iloc[i]; back = cl.iloc[i-20]
    r = (cur / back - 1).replace([np.inf, -np.inf], np.nan).dropna()
    rps[d] = r.rank(pct=True) * 100

fr = []
for _, s in sig.iterrows():
    d = s['trade_date']; c = str(s['stock_code']).zfill(6)
    i = idx(d)
    if c not in cl.columns or i + 5 >= len(days): continue
    nxt = days[i+1]
    o = op.at[nxt, c]
    if pd.isna(o): continue
    c5 = cl.at[days[i+5], c]
    hv = [hi.at[x, c] for x in days[i+1:i+6] if pd.notna(hi.at[x, c])]
    lv = [lo.at[x, c] for x in days[i+1:i+6] if pd.notna(lo.at[x, c])]
    volr = None
    if i >= 5:
        base = [vo.at[days[j], c] for j in range(i-5, i) if pd.notna(vo.at[days[j], c])]
        vt = vo.at[d, c]
        if base and pd.notna(vt) and np.mean(base) > 0:
            volr = float(vt/np.mean(base))
    fr.append(dict(date=d, code=c, name=s['stock_name'], strength=s['strength'],
                   pct_3d=s['pct_3d'], amplitude=s['amplitude'],
                   vol_ratio=volr,
                   rps20=float(rps[d].get(c, np.nan)) if d in rps else np.nan,
                   dist_ma20=(s['current_price']/s['ma20']-1)*100 if s['ma20'] else np.nan,
                   fwd5=(c5/o-1)*100,
                   mfe5=(max(hv)/o-1)*100 if hv else np.nan,
                   mae5=(min(lv)/o-1)*100 if lv else np.nan,
                   mkt5=cum_mkt(d, days[i+5])*100))
fdf = pd.DataFrame(fr)
fdf['excess5'] = fdf['fwd5'] - fdf['mkt5']
print('因子样本有效', len(fdf))

def spearman(x, y):
    m = pd.notna(x) & pd.notna(y)
    if m.sum() < 8: return float('nan'), int(m.sum())
    return float(pd.Series(x[m]).rank().corr(pd.Series(y[m]).rank())), int(m.sum())

feats = ['strength', 'vol_ratio', 'rps20', 'dist_ma20', 'pct_3d', 'amplitude']
tgt = 'excess5'
print('\n=== 因子 vs 5日超额收益（Spearman，逐日IC + 合并）')
ic_tab = {}
for f in feats:
    per = []
    for d, g in fdf.groupby('date'):
        ic, n = spearman(g[f].values.astype(float), g[tgt].values.astype(float))
        per.append((d, ic, n))
    pool, npool = spearman(fdf[f].values.astype(float), fdf[tgt].values.astype(float))
    ics = [p[1] for p in per if pd.notna(p[1])]
    ic_tab[f] = dict(per_day=per, pooled=pool, n=npool, mean_ic=float(np.mean(ics)) if ics else float('nan'))
    print(f'{f:10s} pooled={pool:+.3f} (n={npool})  meanIC={np.mean(ics) if ics else float("nan"):+.3f}  per_day={[(p[0][5:], round(p[1],2), p[2]) for p in per]}')

# 分组均值
print('\n=== 力度分组（合并3日）')
fdf['g'] = pd.qcut(fdf['strength'], 3, labels=['低', '中', '高'])
print(fdf.groupby('g', observed=True).agg(n=('fwd5','size'), fwd5=('fwd5','mean'), excess5=('excess5','mean'), mfe5=('mfe5','mean'), mae5=('mae5','mean')).round(2).to_string())
print('\n=== 量能分组')
fdf['gv'] = pd.qcut(fdf['vol_ratio'], 3, labels=['缩量', '平量', '放量'])
print(fdf.groupby('gv', observed=True).agg(n=('fwd5','size'), fwd5=('fwd5','mean'), excess5=('excess5','mean'), mae5=('mae5','mean')).round(2).to_string())
print('\n=== RPS20 分组')
fdf['gr'] = pd.qcut(fdf['rps20'], 3, labels=['弱', '中', '强'])
print(fdf.groupby('gr', observed=True).agg(n=('fwd5','size'), fwd5=('fwd5','mean'), excess5=('excess5','mean'), mae5=('mae5','mean')).round(2).to_string())
print('\n=== 全样本基准')
print(f'fwd5 mean={fdf.fwd5.mean():.2f}% median={fdf.fwd5.median():.2f}% 正收益占比={(fdf.fwd5>0).mean()*100:.0f}%  mkt5 mean={fdf.mkt5.mean():.2f}%  excess5 mean={fdf.excess5.mean():.2f}%')

out = dict(week=wk.to_dict('records'), attribution=att, factor_ic=ic_tab,
           factor_n=len(fdf), factor_rows=fdf.round(3).to_dict('records'),
           mkt_ret=mkt_ret.loc[mkt_ret.index >= '2026-11-16'].round(4).to_dict())
with open(OUT, 'w') as f:
    json.dump(out, f, ensure_ascii=False, indent=1, default=str)
print('\nsaved', OUT)
