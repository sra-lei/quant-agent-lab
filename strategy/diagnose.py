#!/usr/bin/env python3
"""诊断问题：看新浪数据到底是什么格式"""
import akshare as ak

df = ak.stock_zh_a_spot()
print(f"列: {list(df.columns)}")
print(f"总行数: {len(df)}")
print(f"\n代码列类型: {df['代码'].dtype}")

codes = df['代码'].astype(str)
for prefix in ['60', '00', '30', '68', 'bj', '4', '8', '83', '87', '92']:
    cnt = sum(1 for c in codes if c.startswith(prefix))
    if cnt > 0:
        print(f"  {prefix}...: {cnt}")
    # 只看前几个示例
    samples = [c for c in codes if c.startswith(prefix)][:3]
    if samples:
        print(f"    示例: {samples}")

# 过滤测试
st_count = sum(1 for n in df['名称'].astype(str) if 'ST' in n.upper())
print(f"\nST/*ST: {st_count}")

# 统计最终过滤后
wanted = 0
for _, r in df.iterrows():
    c = str(r['代码']).strip()
    n = str(r['名称']).strip()
    if 'ST' in n.upper() or '*ST' in n.upper():
        continue
    if c.startswith(('60','00','001','002','30')):
        wanted += 1

print(f"\n过滤后（主板+创业板，排除ST）: {wanted}")
