#!/usr/bin/env python3
"""
缠论因子计算 + 持久化到 zvt 因子DB
读取 zen_v3_result.txt 的股票列表，跑 ZenFactor 并保存到数据库
"""
import os, sys, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")

from datetime import datetime, timedelta

DB = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")
ZEN_RESULT = os.path.expanduser("~/zvt-home/zen_v3_result.txt")

def parse_entity_ids(filepath):
    """从结果文件解析 entity_id 列表."""
    ids = []
    with open(filepath) as f:
        for line in f:
            if "力度:" not in line:
                continue
            sid = line.strip().split("|")[0].strip()
            if sid.startswith("stock_") and sid not in ids:
                ids.append(sid)
    return ids

def get_latest_kdata_date():
    """获取 EM K线库最新日期."""
    import sqlite3
    conn = sqlite3.connect(DB)
    d = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
    conn.close()
    return d

def main():
    print("=== \U0001f3b1 缠论因子计算 + 持久化 ===\n")
    
    # 1. Get stock list
    print("[1/3] 加载股票列表...")
    entity_ids = parse_entity_ids(ZEN_RESULT)
    print("  \u2192 %d 只待计算" % len(entity_ids))
    if not entity_ids:
        print("  \u26a0\ufe0f 无数据")
        return
    
    last_date = get_latest_kdata_date()
    print("  K线最新日期: %s" % last_date)
    
    # 2. Compute ZenFactor for all stocks
    print("[2/3] 计算 ZenFactor (共%d只, 分批每批20只)..." % len(entity_ids))
    
    from zvt.factors.zen.zen_factor import TrendingFactor
    
    batch_size = 20
    total = 0
    
    for i in range(0, len(entity_ids), batch_size):
        batch = entity_ids[i:i+batch_size]
        batch_num = i//batch_size + 1
        total_batches = (len(entity_ids) + batch_size - 1) // batch_size
        print("  批次 %d/%d (%d-%d)..." % (batch_num, total_batches, i+1, min(i+batch_size, len(entity_ids))))
        
        try:
            factor = TrendingFactor(
                entity_ids=batch,
                start_timestamp='2025-01-01',
                end_timestamp=last_date,
                provider='em',
                need_persist=True,        # ✨ 关键：持久化到因子DB
                only_compute_factor=False,
                only_load_factor=False,
            )
            factor.run()
            
            # Check how many got computed
            if factor.factor_df is not None and len(factor.factor_df) > 0:
                codes = factor.factor_df.index.get_level_values(0).nunique()
                print("    \u2705 %d 只计算完成" % codes)
                total += codes
            else:
                print("    \u26a0\ufe0f 无结果")
        
        except Exception as e:
            print("    \u274c 批次失败: %s" % e)
        
        # Brief pause between batches
        if i + batch_size < len(entity_ids):
            time.sleep(1)
    
    print("\n  \u2705 总计计算 %d 只股票" % total)
    
    # 3. Verify
    print("[3/3] 验证因子DB...")
    import sqlite3
    factor_db = os.path.expanduser("~/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db")
    if os.path.exists(factor_db):
        conn = sqlite3.connect(factor_db)
        cnt = conn.execute("SELECT COUNT(*) FROM stock_1d_zen_factor").fetchone()[0]
        latest = conn.execute("SELECT MAX(timestamp) FROM stock_1d_zen_factor").fetchone()[0]
        di_count = conn.execute("SELECT COUNT(*) FROM stock_1d_zen_factor WHERE bi_di = 1 AND timestamp = ?", (latest,)).fetchone()[0]
        print("  因子DB: %d 条数据" % cnt)
        print("  最新日期: %s" % latest)
        print("  底分型信号: %d 只" % di_count)
        conn.close()
    else:
        print("  \u26a0\ufe0f 因子DB未生成")
    
    print("\n\u2705 完成!")

if __name__ == "__main__":
    main()
