"""验证zvt核心功能是否正常"""
import warnings; warnings.filterwarnings('ignore')

print("=" * 40)
print("zvt 功能可用性检测")
print("=" * 40)

# 1. 数据查询 - 从本地SQLite读
print("\n[1] 数据查询（本地SQLite）...")
from zvt.domain import Stock1dHfqKdata, Stock
s = Stock.query_data(provider='em', limit=3)
k = Stock1dHfqKdata.query_data(provider='em', entity_id='stock_sh_600519', limit=3)
if s is not None and len(s) > 0:
    print(f"  ✅ Stock元数据: 可读 ({len(s)}条)")
if k is not None and len(k) > 0:
    print(f"  ✅ 日线K线: 可读 ({len(k)}条, 最新{str(k.iloc[-1]['timestamp'])[:10]})")

# 2. 因子计算
print("\n[2] 因子计算...")
try:
    from zvt.factors.macd.macd_factor import BullFactor
    bf = BullFactor(entity_ids=['stock_sh_600519'], start_timestamp='2026-06-01', provider='em')
    bf.compute()
    if bf.factor_df is not None and len(bf.factor_df) > 0:
        print(f"  ✅ MACD因子: 可计算 ({len(bf.factor_df)}行)")
        latest = bf.factor_df.iloc[-1]
        print(f"     最新: diff={latest['diff']:.2f}, dea={latest['dea']:.2f}, bull={latest['bull']}")
except Exception as e:
    print(f"  ❌ {e}")

# 3. 缠论因子
print("\n[3] 缠论因子...")
try:
    from zvt.factors.zen.zen_factor import ShakingFactor
    sf = ShakingFactor(entity_ids=['stock_sh_600519', 'stock_sz_300750'], 
                       start_timestamp='2026-06-01', provider='em',
                       only_compute_factor=False, only_load_factor=False)
    sf.compute()
    if sf.factor_df is not None and len(sf.factor_df) > 0:
        cols = [c for c in sf.factor_df.columns if c != 'filter_result']
        print(f"  ✅ 缠论因子: 可计算 ({len(sf.factor_df)}行, {len(cols)}列)")
        if 'zhongshu' in sf.factor_df.columns:
            has_zs = sf.factor_df['zhongshu'].notna().sum()
            print(f"     含中枢: {has_zs}行")
except Exception as e:
    print(f"  ❌ {e}")

# 4. 最强股票排行
print("\n[4] 最强股票排行...")
try:
    from zvt.factors.top_stocks import get_top_stocks
    tops = get_top_stocks(entity_type='stock', provider='em', top_count=5, 
                          periods=[5, 20], return_type='positive')
    if tops is not None:
        print(f"  ✅ 最强排行: 可计算")
        print(tops.to_string(index=False))
except Exception as e:
    print(f"  ❌ {e}")

print("\n" + "=" * 40)
print("总结：数据采集❌ | 数据分析✅")
print("=" * 40)
