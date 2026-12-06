#!/usr/bin/env python3
"""统计各板块数量"""
import akshare as ak
stocks = ak.stock_zh_a_spot()

# 板块统计
boards = {
    '沪主板(60)': 0, '深主板(00/001/002)': 0, 
    '创业板(30)': 0, '科创板(68)': 0, '北交所': 0,
    'ST/*ST': 0
}
st_count = 0
filtered = []

for _, r in stocks.iterrows():
    code = str(r['代码']).strip()
    name = str(r['名称']).strip()
    
    is_st = 'ST' in name.upper() or '*ST' in name.upper()
    if is_st: st_count += 1
    
    if code.startswith('60'): 
        if not is_st: filtered.append(r)
        boards['沪主板(60)'] += 1
    elif code.startswith(('00','001','002')): 
        if not is_st: filtered.append(r)
        boards['深主板(00/001/002)'] += 1
    elif code.startswith('30'): 
        if not is_st: filtered.append(r)
        boards['创业板(30)'] += 1
    elif code.startswith(('68','689')): boards['科创板(68)'] += 1
    elif code.startswith(('4','8','83','87','92','bj','BJ')): boards['北交所'] += 1

print("=== 板块分布 ===")
for k, v in boards.items():
    print(f"  {k}: {v}")
print(f"\nST/*ST: {st_count}")
print(f"\n✅ 将同步: {len(filtered)} 只股票")
print(f"预计耗时: ~{len(filtered) * 0.4 / 3:.0f} 秒（并发3线程）")
