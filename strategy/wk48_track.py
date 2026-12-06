#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""2026-W48 周度复盘：本周(11-23~11-27)信号跟踪 + 失效归因 + 因子有效性(5/10日)。只读库。"""
import os, json, sqlite3
import numpy as np
import pandas as pd

HOME = os.path.expanduser('~')
KDB = f'{HOME}/zvt-home/data/em/em_stock_1d_hfq_kdata.db'
MDB = f'{HOME}/zvt-home/data/em/em_stock_meta.db'
SDB = f'{HOME}/zvt-home/trade_signals.db'
OUT = f'{HOME}/zvt-home/weekly_2026W48.json'

START = '2026-08-20'
END = '2026-11-27'

# ---------------- 1. 行情 ----------------
con = sqlite3.connect(KDB)
df = pd.read_sql_query(
    "select code, timestamp, open, close, high, low, volume, turnover "
    "from stock_1d_hfq_kdata where timestamp>=? and timestamp<=?",
    con, params=(START, END + ' 23:59:59'))
con.close()
df['d'] = df['timestamp'].str[:10]
df['code'] = df['code'].astype(str).str.zfill(6)
df = df.drop_duplicates(['code', 'd']).sort_values(['code', 'd']).reset_index(drop=True)
days = sorted(df['d'].unique())
print('交易日数', len(days), '首末', days[0], days[-1])

# 名称
mcon = sqlite3.connect(MDB)
nm = pd.read_sql_query("select code, name from stock", mcon)
ind = pd.read_sql_query("select code, industry from stock_industry", mcon)
mcon.close()
nm['code'] = nm['code'].astype(str).str.zfill(6)
ind['code'] = ind['code'].astype(str).str.zfill(6)
NAME = dict(zip(nm['code'], nm['name']))
IND = dict(zip(ind['code'], ind['industry']))

df['ret1'] = df['close'] / df.groupby('code')['close'].shift(1) - 1
df = df.merge(ind, on='code', how='left')
mkt_ret = df.groupby('d')['ret1'].median()
ind_ret = df.pivot_table(index='d', columns='industry', values='ret1', aggfunc='median').reindex(days)

cl = df.pivot_table(index='d', columns='code', values='close').reindex(days)
op = df.pivot_table(index='d', columns='code', values='open').reindex(days)
hi = df.pivot_table(index='d', columns='code', values='high').reindex(days)
lo = df.pivot_table(index='d', columns='code', values='low').reindex(days)
vo = df.pivot_table(index='d', columns='code', values='volume').reindex(days)
TO = df.pivot_table(index='d', columns='code', values='turnover').reindex(days)

def idx(d): return days.index(d)
def cum_mkt(a, b):
    seg = mkt_ret[(mkt_ret.index > a) & (mkt_ret.index <= b)]
    return float((1 + seg).prod() - 1) if len(seg) else np.nan
def cum_ind(name, a, b):
    if name not in ind_ret.columns: return np.nan
    s = ind_ret[name]
    s = s[(s.index > a) & (s.index <= b)].dropna()
    return float((1 + s).prod() - 1) if len(s) else np.nan

print('\n=== 本周每日全市场')
for d in days:
    if d < '2026-11-20': continue
    row = df[df['d'] == d]
    up = (row['ret1'] > 0).sum(); dn = (row['ret1'] < 0).sum()
    print(f"{d}  n={len(row):4d}  中位={row['ret1'].median()*100:+6.2f}%  涨/跌={up}/{dn}  成交={row['turnover'].sum()/1e8:8.0f}亿")

# ---------------- 2. 本周候选（报告权威口径） ----------------
W = [
 dict(sig='2026-11-23', code='300783', buy=16.02, struct='一买底', strength=0.0782, sig_close=17.30),
 dict(sig='2026-11-23', code='002983', buy=22.71, struct='二买',   strength=0.0603, sig_close=24.98),
 dict(sig='2026-11-23', code='002533', buy=9.92,  struct='类二买', strength=0.0442, sig_close=10.29),
 dict(sig='2026-11-23', code='002077', buy=10.90, struct='一买底', strength=0.0357, sig_close=11.95),
 dict(sig='2026-11-24', code='002226', buy=4.92,  struct='二买',   strength=0.1170, sig_close=5.18),
 dict(sig='2026-11-24', code='603170', buy=13.04, struct='二买',   strength=0.0743, sig_close=13.41),
 dict(sig='2026-11-24', code='600258', buy=12.53, struct='一买底', strength=0.0421, sig_close=13.27),
 dict(sig='2026-11-24', code='000729', buy=11.30, struct='二买',   strength=0.0201, sig_close=11.43),
 dict(sig='2026-11-25', code='601088', buy=49.80, struct='类二买', strength=0.0538, sig_close=51.82),
 dict(sig='2026-11-25', code='600519', buy=1420.00, struct='类二买', strength=0.0514, sig_close=1474.84),
 dict(sig='2026-11-26', code='301265', buy=22.40, struct='二买',   strength=0.0736, sig_close=24.38),
 dict(sig='2026-11-27', code='300783', buy=16.44, struct='二买',   strength=0.0508, sig_close=17.29),
 dict(sig='2026-11-27', code='600751', buy=2.54,  struct='二买',   strength=0.0389, sig_close=2.67),
]

rows = []
for s in W:
    c = s['code']
    rec = dict(s, name=NAME.get(c, '?'), ind=IND.get(c, '?'), horizon=0)
    if c not in cl.columns:
        rec['status'] = '无数据'; rows.append(rec); continue
    i0 = idx(s['sig'])
    fwd = days[i0 + 1:]
    entry = s['buy']
    rec['horizon'] = len(fwd)
    # 信号日当日是否已触及买点（仅记备注）
    lv0 = lo.at[s['sig'], c]
    rec['touch_on_sig_day'] = bool(pd.notna(lv0) and lv0 <= entry * 1.01)
    filled, fill_day = False, None
    for d in fwd:
        v = lo.at[d, c]
        if pd.notna(v) and v <= entry * 1.01:
            filled, fill_day = True, d
            break
    if filled:
        after = days[idx(fill_day):]
        cv = [(d, cl.at[d, c]) for d in after if pd.notna(cl.at[d, c])]
        exit_d = exit_px = None
        for d, v in cv:
            if v < entry:
                exit_d, exit_px = d, float(v); break
        if exit_d is None and cv:
            exit_d, exit_px = cv[-1][0], float(cv[-1][1])
        hold = [d for d in after if d <= exit_d]
        post = [d for d in hold if d > fill_day]
        hv = [hi.at[d, c] for d in post if pd.notna(hi.at[d, c])]
        lvv = [lo.at[d, c] for d in hold if pd.notna(lo.at[d, c])]
        rec.update(status='已触发', fill_day=fill_day, exit_day=exit_d,
                   rule_ret=(exit_px / entry - 1) * 100,
                   broke=bool(exit_px < entry), broke_day=exit_d if exit_px < entry else None,
                   mfe=(max(hv) / entry - 1) * 100 if hv else np.nan,
                   mae=(min(lvv) / entry - 1) * 100 if lvv else np.nan,
                   hold_to_end=(cv[-1][1] / entry - 1) * 100,
                   last_day=hold[-1],
                   mkt_win=cum_mkt(s['sig'], hold[-1]) * 100,
                   ind_win=cum_ind(rec['ind'], s['sig'], hold[-1]) * 100)
    else:
        rec.update(status='未触发', fill_day=None, exit_day=None, rule_ret=np.nan,
                   broke=None, broke_day=None, mfe=np.nan, mae=np.nan,
                   hold_to_end=np.nan, last_day=None, mkt_win=np.nan, ind_win=np.nan)
    # T+1 开盘直接买，持到 11-27
    if fwd:
        nxt = fwd[0]
        o = op.at[nxt, c]
        if pd.notna(o):
            rec['t1_open'] = float(o)
            rec['t1_ret_end'] = (float(cl.at[days[-1], c]) / o - 1) * 100
            rec['t1_mfe'] = (max([hi.at[d, c] for d in fwd if pd.notna(hi.at[d, c])]) / o - 1) * 100
            rec['t1_mae'] = (min([lo.at[d, c] for d in fwd if pd.notna(lo.at[d, c])]) / o - 1) * 100
            rec['t1_mkt'] = cum_mkt(s['sig'], days[-1]) * 100
            rec['t1_excess'] = rec['t1_ret_end'] - rec['t1_mkt']
    # 期末状态（11-27 收盘 vs 买点）
    if c in cl.columns and pd.notna(cl.at[days[-1], c]):
        rec['end_close'] = float(cl.at[days[-1], c])
        rec['end_dist'] = (rec['end_close'] / entry - 1) * 100
    rows.append(rec)

wk = pd.DataFrame(rows)
pd.set_option('display.width', 250, 'display.max_columns', 50)
print('\n=== 本周候选（n=%d）' % len(wk))
print(wk[['sig','code','name','struct','strength','buy','sig_close','horizon','status','fill_day','exit_day',
          'rule_ret','mfe','mae','hold_to_end','broke','end_dist']].round(2).to_string(index=False))

trig = wk[wk['status'] == '已触发']
print('\n触发 %d/%d = %.1f%%' % (len(trig), len(wk), 100 * len(trig) / len(wk)))
print('纪律口径：mean=%+.2f%% median=%+.2f%% 胜率=%.0f%%' % (trig['rule_ret'].mean(), trig['rule_ret'].median(), 100 * (trig['rule_ret'] > 0).mean()))
print('MFE mean=%+.2f%% median=%+.2f%%' % (trig['mfe'].mean(), trig['mfe'].median()))
print('MAE mean=%+.2f%% worst=%+.2f%%' % (trig['mae'].mean(), trig['mae'].min()))
print('持到期末：mean=%+.2f%% median=%+.2f%% 胜率=%.0f%%' % (trig['hold_to_end'].mean(), trig['hold_to_end'].median(), 100 * (trig['hold_to_end'] > 0).mean()))

t1 = wk[wk['t1_ret_end'].notna()]
print('\nT+1开盘买/持到11-27：n=%d mean=%+.2f%% median=%+.2f%% 胜率=%.0f%% 超额mean=%+.2f%% 超额中位=%+.2f%%' % (
    len(t1), t1['t1_ret_end'].mean(), t1['t1_ret_end'].median(), 100 * (t1['t1_ret_end'] > 0).mean(),
    t1['t1_excess'].mean(), t1['t1_excess'].median()))

# 归因
print('\n=== 归因：纪律口径亏损单 / 未盈利单')
att = []
for _, r in wk.iterrows():
    if r['status'] != '已触发': continue
    lab = []
    if pd.notna(r['rule_ret']) and r['rule_ret'] <= 0:
        if r['struct'] == '一买底': lab.append('结构（一买底当二买）')
        if pd.notna(r['ind_win']) and pd.notna(r['mkt_win']) and r['ind_win'] <= r['mkt_win'] - 1.0: lab.append('板块拖累')
        if pd.notna(r['mkt_win']) and r['mkt_win'] <= -1.0: lab.append('大盘拖累')
        if not lab: lab.append('个股自身')
    att.append(dict(code=r['code'], name=r['name'], struct=r['struct'], ret=round(r['rule_ret'], 2),
                    mkt=round(r['mkt_win'], 2) if pd.notna(r['mkt_win']) else None,
                    sec=round(r['ind_win'], 2) if pd.notna(r['ind_win']) else None, labels='+'.join(lab)))
for a in att: print(a)

out = dict(week=wk.round(4).to_dict('records'), attribution=att,
           days=[dict(d=d, med=float(mkt_ret.get(d, np.nan)),
                      up=int((df[df.d == d]['ret1'] > 0).sum()), dn=int((df[df.d == d]['ret1'] < 0).sum()),
                      to=float(df[df.d == d]['turnover'].sum())) for d in days if d >= '2026-11-16'])
with open(OUT, 'w') as f: json.dump(out, f, ensure_ascii=False, indent=1, default=str)
print('\nsaved', OUT)
