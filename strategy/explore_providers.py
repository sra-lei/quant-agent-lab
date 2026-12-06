#!/usr/bin/env python3
"""探索zvt数据源 - 看看有哪些provider可选"""
import warnings
warnings.filterwarnings('ignore')

# 1. 查看所有可用的 provider
from zvt.contract import Provider
print("=== 可用 Providers ===")
for p in dir(Provider):
    if not p.startswith('_'):
        print(f"  {p}")

# 2. 查看 EM Kdata Recorder 的具体参数
print("\n=== EMStockKdataRecorder 参数 ===")
from zvt.recorders.em import EMStockKdataRecorder
import inspect
sig = inspect.signature(EMStockKdataRecorder.__init__)
print(f"  签名: {sig}")

# 3. 查看有没有 ak share recorder
print("\n=== 搜索 akshare recorder ===")
from zvt.utils import find_modules
try:
    from zvt.recorders import em, sina, exchange
    for mod_name, mod in [('em', em), ('sina', sina), ('exchange', exchange)]:
        for name in dir(mod):
            if 'recorder' in name.lower() or 'kdata' in name.lower():
                print(f"  {mod_name}.{name}")
except Exception as e:
    print(f"  {e}")

# 4. 看 zvt 的 provider 配置
print("\n=== 尝试设置 provider ===")
from zvt import zvt_config
print(f"当前 config: {zvt_config}")

print("\n✅ 探索完成")
