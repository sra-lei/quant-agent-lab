#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""补充：扩张跟踪池 + 指数近 10 日明细"""
import os, sqlite3, json
import akshare as ak

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_1d_hfq_kdata.db')
META = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
con = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
cur = con.cursor()
m = sqlite3.connect(f'file:{META}?mode=ro', uri=True)
mc = m.cursor()
ind = {c: i for c, i in mc.execute("SELECT code, industry FROM stock_industry")}

pool = {
    '002329': ('皇氏集团', 3.60), '002289': ('宇顺电子', 30.72), '301479': ('弘景光电', 42.78),
    '301285': ('鸿日达', 73.99), '002062': ('宏润建设', 7.46), '300314': ('戴维医疗', 14.45),
    '600229': ('城市传媒', 5.68), '000892': ('欢瑞世纪', 4.61), '002317': ('众生药业', 24.74),
    '300746': ('汉嘉数智', 12.36), '600202': ('哈空调', 5.13),
}
print("== 顺延跟踪池（现价=11-18 收盘）==")
out = []
for code, (nm, buy) in pool.items():
    hist = cur.execute("SELECT timestamp,close,low,high,volume FROM stock_1d_hfq_kdata WHERE code=? ORDER BY timestamp DESC LIMIT 3", (code,)).fetchall()
    if not hist:
        print(code, nm, "无数据"); continue
    c = hist[0][1]
    prevc = hist[1][1] if len(hist) > 1 else c
    dist = (c / buy - 1) * 100
    flag = '破位' if c < buy else ('过期·追高' if dist > 10 else '有效')
    print("%s %-5s 买点%7.2f 收%7.2f 距%+7.2f%% 单日%+6.2f%% %-6s %s" % (
        code, nm, buy, c, dist, (c / prevc - 1) * 100, ind.get(code, '?'), flag))
    out.append({'code': code, 'name': nm, 'buy': buy, 'close': c, 'dist': round(dist, 2), 'flag': flag})

print("\n== 上证近 8 日 OHLC ==")
try:
    df = ak.stock_zh_index_daily(symbol='sh000001')
    df['date'] = df['date'].astype(str).str[:10]
    df = df[df['date'] <= '2026-11-18'].tail(8)
    for _, r in df.iterrows():
        print("%s O%.2f H%.2f L%.2f C%.2f" % (r['date'], r['open'], r['high'], r['low'], r['close']))
    last20 = df  # noqa
except Exception as e:
    print("index fail", e)

print("\n== 创业板近 6 日 ==")
try:
    df = ak.stock_zh_index_daily(symbol='sz399006')
    df['date'] = df['date'].astype(str).str[:10]
    df = df[df['date'] <= '2026-11-18'].tail(6)
    for _, r in df.iterrows():
        print("%s O%.2f H%.2f L%.2f C%.2f" % (r['date'], r['open'], r['high'], r['low'], r['close']))
except Exception as e:
    print("index fail", e)

json.dump(out, open(os.path.expanduser('~/zvt-home/track_1119_ext.json'), 'w'), ensure_ascii=False)
con.close(); m.close()
