#!/usr/bin/env python3
"""诊断：看新浪数据的代码格式"""
import akshare as ak

df = ak.stock_zh_a_spot()
print(f"总行数: {len(df)}")
print(f"列名: {list(df.columns)}")

# 看非bj的代码长什么样
codes = df['代码'].astype(str)
non_bj = [c for c in codes if not c.startswith(('bj','BJ'))]
print(f"\n非bj代码数: {len(non_bj)}")
print(f"前10个非bj代码: {non_bj[:10]}")
print(f"所有非bj代码前缀分布:")
from collections import Counter
prefixes = Counter(c[:2] for c in non_bj)
for p, cnt in sorted(prefixes.items(), key=lambda x: -x[1])[:15]:
    print(f"  {p}...: {cnt}")
