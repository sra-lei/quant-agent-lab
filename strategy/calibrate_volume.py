"""用历史信号标定量能阈值：shrink / expand 分档 vs 未来 5/10 日收益。"""
import os, sqlite3, statistics
from collections import defaultdict

HOME = os.path.expanduser("~")
SIG = os.path.join(HOME, "zvt-home/trade_signals.db")
KD = os.path.join(HOME, "zvt-home/data/em/em_stock_1d_hfq_kdata.db")
ZEN = os.path.join(HOME, "zvt-home/data/zvt/zvt_stock_1d_zen_factor.db")

s = sqlite3.connect("file:%s?mode=ro" % SIG, uri=True)
kd = sqlite3.connect("file:%s?mode=ro" % KD, uri=True)
z = sqlite3.connect("file:%s?mode=ro" % ZEN, uri=True)

rows = s.execute("""SELECT trade_date, stock_code FROM daily_signals
                    WHERE signal_type='日线二买' AND trade_date >= '2026-09-01'
                    ORDER BY trade_date""").fetchall()
print("样本信号数（≥2026-09-01）:", len(rows))

by_code = defaultdict(list)
for td, code in rows:
    by_code[code].append(td)

samples = []
for code, tds in by_code.items():
    ex = "sh" if code.startswith("6") else "sz"
    eid = "stock_%s_%s" % (ex, code)
    kr = kd.execute("""
        SELECT substr(timestamp,1,10) d, close, volume FROM stock_1d_hfq_kdata
        WHERE entity_id=? ORDER BY timestamp
    """, (eid,)).fetchall()
    if len(kr) < 60:
        continue
    dates = [r[0] for r in kr]
    closes = [float(r[1] or 0) for r in kr]
    vols = [float(r[2] or 0) for r in kr]
    idx = {d: i for i, d in enumerate(dates)}

    # 该股票所有正分型日
    fx = [r[0] for r in z.execute("""
        SELECT substr(timestamp,1,10) FROM stock_1d_zen_factor
        WHERE entity_id=? AND fenxing_power > 0 ORDER BY timestamp
    """, (eid,)).fetchall()]

    for td in tds:
        i = idx.get(td)
        if i is None or i < 26:
            continue
        # 信号日 = <= td 的最后一个正分型日
        cand = [d for d in fx if d <= td]
        if not cand:
            continue
        sd = cand[-1]
        si = idx.get(sd)
        if si is None or si < 25:
            continue
        rec = vols[si - 5: si]      # 分型日之前 5 根
        base = vols[si - 25: si - 5]  # 再往前 20 根
        if len(rec) < 5 or len(base) < 20 or sum(base) <= 0:
            continue
        shrink = (sum(rec) / 5) / (sum(base) / 20)

        # 放量：以 td 当日为“最新日”
        prev = vols[i - 5: i]
        if len(prev) < 5 or sum(prev) <= 0:
            continue
        expand = vols[i] / (sum(prev) / 5)

        fwd = {}
        for n in (5, 10):
            fwd[n] = (closes[i + n] / closes[i] - 1) if i + n < len(closes) else None

        samples.append({'td': td, 'code': code, 'shrink': shrink, 'expand': expand,
                        'r5': fwd[5], 'r10': fwd[10]})

print("可用样本（含前向收益）:", len(samples))
valid5 = [x for x in samples if x['r5'] is not None]
print("有5日收益:", len(valid5))

def bucket(xs, lo, hi):
    v = [x for x in xs if (lo is None or x['shrink'] > lo) and (hi is None or x['shrink'] <= hi)]
    if not v:
        return None
    r5 = [x['r5'] for x in v if x['r5'] is not None]
    win = sum(1 for r in r5 if r > 0) / len(r5) * 100 if r5 else 0
    avg = statistics.mean(r5) * 100 if r5 else 0
    return len(v), win, avg

print("\n=== 按 shrink（缩量程度）分档 ===")
print(" 区间           样本  5日胜率  5日均收益")
for lo, hi, label in [(None, 0.7, "≤0.70 明显缩量"), (0.7, 0.9, "0.70-0.90"),
                      (0.9, 1.1, "0.90-1.10"), (1.1, 1.4, "1.10-1.40"),
                      (1.4, None, ">1.40 放量回调")]:
    b = bucket(valid5, lo, hi)
    if b:
        print(" %-14s %5d  %6.1f%%  %+7.2f%%" % (label, b[0], b[1], b[2]))

print("\n=== 按 expand（企稳放量）分档 ===")
def bucket_e(xs, lo, hi):
    v = [x for x in xs if (lo is None or x['expand'] > lo) and (hi is None or x['expand'] <= hi)]
    if not v:
        return None
    r5 = [x['r5'] for x in v if x['r5'] is not None]
    win = sum(1 for r in r5 if r > 0) / len(r5) * 100 if r5 else 0
    avg = statistics.mean(r5) * 100 if r5 else 0
    return len(v), win, avg

print(" 区间           样本  5日胜率  5日均收益")
for lo, hi, label in [(None, 0.8, "≤0.80 缩量"), (0.8, 1.0, "0.80-1.00"),
                      (1.0, 1.3, "1.00-1.30"), (1.3, 1.8, "1.30-1.80"),
                      (1.8, None, ">1.80 明显放量")]:
    b = bucket_e(valid5, lo, hi)
    if b:
        print(" %-14s %5d  %6.1f%%  %+7.2f%%" % (label, b[0], b[1], b[2]))

# 基线
base = [x['r5'] for x in valid5 if x['r5'] is not None]
print("\n=== 全部信号基线 ===")
print("  样本 %d | 5日胜率 %.1f%% | 5日均收益 %+.2f%% | 中位 %+.2f%%"
      % (len(base), sum(1 for r in base if r > 0) / len(base) * 100,
         statistics.mean(base) * 100, statistics.median(base) * 100))
