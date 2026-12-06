#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对信号池结果复跑 TrendingFactor，补齐 触发日期 / 二买低点 / 距入场价 / 结构类型。
用法: python3 detail_report.py [code1 code2 ...]  (缺省读 trade_signals.db 当日全部)
输出 JSON 到 stdout 同时写文件。
"""
import warnings, sys, os, json, io, contextlib
warnings.filterwarnings('ignore')
import sqlite3, pandas as pd
from datetime import datetime

sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")
import zvt  # noqa

TRADE_DATE = os.environ.get("TRADE_DATE", datetime.now().strftime("%Y-%m-%d"))
START_DATE = "2025-01-01"
META = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
SIGDB = os.path.expanduser("~/zvt-home/trade_signals.db")
OUT = os.path.expanduser("~/zvt-home/detail_%s.json" % TRADE_DATE.replace('-', ''))


def eid_of(code):
    return ("stock_sh_%s" % code) if code.startswith('6') else ("stock_sz_%s" % code)


def load_codes():
    con = sqlite3.connect(SIGDB)
    rows = con.execute("""SELECT stock_code, strength, current_price, main_tag FROM daily_signals
                          WHERE signal_type='日线二买' AND trade_date=? ORDER BY strength DESC""",
                       (TRADE_DATE,)).fetchall()
    con.close()
    if len(sys.argv) > 1:
        want = [c.strip() for c in sys.argv[1:]]
        m = {r[0]: r for r in rows}
        return [m.get(c, (c, None, None, None)) for c in want]
    return rows


def main():
    from zvt.factors.zen.zen_factor import TrendingFactor
    codes = load_codes()
    mdb = sqlite3.connect(META)
    name = {r[0]: r[1] for r in mdb.execute("SELECT code,name FROM stock").fetchall()}
    mdb.close()

    out = []
    for code, strength, price, tag in codes:
        eid = eid_of(code)
        rec = dict(code=code, name=name.get(code, ''), strength=strength, close=price, tag=tag)
        try:
            f = TrendingFactor(entity_ids=[eid], start_timestamp=START_DATE,
                               end_timestamp=TRADE_DATE, provider='em',
                               need_persist=False, only_load_factor=False, only_compute_factor=False)
            with contextlib.redirect_stdout(io.StringIO()):
                f.compute()
            df = f.factor_df
            if df is None or len(df) == 0:
                rec['err'] = 'no factor_df'
                out.append(rec); continue
            s = df.xs(eid, level='entity_id') if isinstance(df.index, pd.MultiIndex) else df
            s = s.dropna(subset=['fenxing_power'])
            fx = s[s['fenxing_power'] > 0]
            if len(fx) == 0:
                rec['err'] = 'no fenxing'
                out.append(rec); continue
            d = fx.index[-1]
            low = float(fx.loc[d, 'low']) if 'low' in fx.columns else None
            rec['trigger_date'] = str(d)[:10]
            rec['buy_low'] = low
            last = s.iloc[-1]
            rec['last_close'] = float(last['close'])
            rec['last_date'] = str(s.index[-1])[:10]
            if low:
                rec['dist_pct'] = round((rec['last_close'] / low - 1) * 100, 2)
                rec['stop'] = round(low * 0.98, 2)
            # 结构判定：当前底是否高于更早的 bi_di 低点
            di = s[s['bi_di'].notna()] if 'bi_di' in s.columns else s.iloc[0:0]
            di_before = di[di.index < d]
            if len(di_before) > 0 and low:
                prev_low = float(di_before.iloc[-1]['low'])
                rec['prev_bi_di_low'] = prev_low
                rec['struct'] = '二买' if low >= prev_low else ('类二买' if low >= prev_low * 0.97 else '破位')
            else:
                rec['struct'] = '二买(无前低可比)'
        except Exception as e:
            rec['err'] = str(e)[:120]
        out.append(rec)
        print("  %s %s 力度=%s 触发=%s 距入场=%s%% 结构=%s" % (
            code, rec.get('name', ''), strength, rec.get('trigger_date'),
            rec.get('dist_pct'), rec.get('struct')), flush=True)

    with open(OUT, 'w') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1, default=str)
    print("WROTE", OUT, "n=", len(out))


if __name__ == '__main__':
    main()
