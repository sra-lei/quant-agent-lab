#!/usr/bin/env python3
"""修复过滤逻辑后的统计"""
import akshare as ak
from collections import Counter

df = ak.stock_zh_a_spot()
codes = df['代码'].astype(str)

# 板块分布
boards = Counter()
for c in codes:
    if c.startswith('sh60'): boards['沪主板(60)'] += 1
    elif c.startswith('sh68'): boards['科创板(68)'] += 1
    elif c.startswith('sh'): boards['沪市其他'] += 1
    elif c.startswith('sz00'): boards['深主板(00)'] += 1
    elif c.startswith('sz30'): boards['创业板(30)'] += 1
    elif c.startswith('sz'): boards['深市其他'] += 1
    elif c.startswith(('bj','BJ')): boards['北交所(bj)'] += 1
    else: boards[f'其他({c[:4]})'] += 1

print("=== 板块分布 ===")
for k, v in sorted(boards.items(), key=lambda x: -x[1]):
    print(f"  {k}: {v}")

# 过滤结果
st_count = 0
wanted = 0
for _, r in df.iterrows():
    c = str(r['代码']).strip()
    n = str(r['名称']).strip()
    if 'ST' in n.upper():
        st_count += 1
        continue
    if c.startswith(('sh60','sz00','sz30')):
        wanted += 1

print(f"\nST/*ST: {st_count}")
print(f"✅ 将同步: {wanted} 只（沪主板+深主板+创业板，排除ST）")
print(f"预计耗时: ~{wanted * 0.5 // 3:.0f}秒 ≈ {wanted * 0.5 / 3 / 60:.1f}分钟（并发3线程）")
