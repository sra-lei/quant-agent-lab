#!/usr/bin/env python3
"""
缠论因子扫描 + 只存有信号的标的到 daily_signals DB
"""
import os, sys, sqlite3, warnings, time
warnings.filterwarnings('ignore')
sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")
from datetime import datetime

EM_META_DB = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
EM_KLINE_DB = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")
SIGNALS_DB = os.path.expanduser("~/zvt-home/trade_signals.db")
ZEN_RESULT = os.path.expanduser("~/zvt-home/zen_v3_result.txt")

def get_stock_names():
    """从 EM meta 加载名称."""
    names = {}
    if not os.path.exists(EM_META_DB):
        return names
    conn = sqlite3.connect(EM_META_DB)
    for code, name in conn.execute("SELECT code, name FROM stock WHERE name IS NOT NULL AND name != ''"):
        names[code.strip()] = name.strip()
    conn.close()
    return names

def get_entity_ids_from_text():
    """从文本文件读取待计算的股票."""
    ids = []
    with open(ZEN_RESULT) as f:
        for line in f:
            if "力度:" not in line:
                continue
            sid = line.strip().split("|")[0].strip()
            if sid.startswith("stock_") and sid not in ids:
                ids.append(sid)
    return ids

def compute_and_filter(entity_ids, names):
    """
    跑 ZenFactor 计算，返回有信号的标的列表。
    返回: [{code, name, exchange, close, high, low, volume, strength, signal_type}, ...]
    """
    from zvt.factors.zen.zen_factor import TrendingFactor
    import pandas as pd
    
    last_date = None
    if os.path.exists(EM_KLINE_DB):
        conn = sqlite3.connect(EM_KLINE_DB)
        last_date = conn.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
        conn.close()
    
    if not last_date:
        print("  ⚠️ 无法获取K线最新日期")
        return []
    
    signals = []
    batch_size = 30
    
    for i in range(0, len(entity_ids), batch_size):
        batch = entity_ids[i:i+batch_size]
        batch_num = i//batch_size + 1
        total = (len(entity_ids) + batch_size - 1) // batch_size
        print("  批次 %d/%d (%d只)..." % (batch_num, total, len(batch)))
        
        try:
            import logging
            logging.getLogger('zvt').setLevel(logging.ERROR)
            
            factor = TrendingFactor(
                entity_ids=batch,
                start_timestamp='2025-01-01',
                end_timestamp=last_date,
                provider='em',
                need_persist=False,
                only_compute_factor=False,
            )
            factor.compute()
            
            if factor.factor_df is not None and len(factor.factor_df) > 0:
                df = factor.factor_df.copy()
                
                # For each stock, check if there was a bottom signal (bi_di)
                # in the last 20 trading days. If so, use its fenxing_power as strength.
                # This matches the "力度" concept from the original zen analysis.
                for eid in df.index.get_level_values(0).unique():
                    s = df.xs(eid, level='entity_id')
                    
                    # Recent 20 days
                    recent = s.tail(20)
                    
                    # Check for bottom signals in the last 20 days
                    bottoms = recent[recent['bi_di'] > 0] if 'bi_di' in recent.columns else pd.DataFrame()
                    
                    if len(bottoms) > 0:
                        # Use the latest bottom signal's strength
                        latest_bottom = bottoms.iloc[-1]
                        strength = latest_bottom.get('fenxing_power', 0)
                        if strength is None or strength == 0:
                            # Fall back to absolute of fenxing_power on latest day
                            strength = abs(s['fenxing_power'].iloc[-1]) if pd.notna(s['fenxing_power'].iloc[-1]) else 0
                    else:
                        # No recent bottom - use latest fenxing_power as fallback
                        strength = s['fenxing_power'].iloc[-1] if 'fenxing_power' in s.columns and pd.notna(s['fenxing_power'].iloc[-1]) else 0
                    
                    if strength and float(strength) > 0:
                        last = s.iloc[-1]
                        if eid.startswith("stock_sh_"):
                            code, exch = eid.replace("stock_sh_", ""), "sh"
                        elif eid.startswith("stock_sz_"):
                            code, exch = eid.replace("stock_sz_", ""), "sz"
                        else:
                            continue
                        
                        signals.append({
                            'code': code, 'exchange': exch,
                            'name': names.get(code, ''),
                            'close': last.get('close'),
                            'high': last.get('high'),
                            'low': last.get('low'),
                            'volume': last.get('volume'),
                            'amount': last.get('turnover'),
                            'strength': float(strength),
                            'signal_type': '底分型',
                        })
                
                batch_signal_count = sum(1 for s in signals if s['strength'] > 0)
                if batch_signal_count > 0:
                    print("    \u2192 %d 只信号" % batch_signal_count)
                else:
                    print("    \u2192 无信号")
            
        except Exception as e:
            print("    ⚠️ 批次失败: %s" % e)
        
        if i + batch_size < len(entity_ids):
            time.sleep(0.5)
    
    return signals

def main():
    print("=== 🔮 缠论因子扫描 %s ===\n" % datetime.now().strftime('%Y-%m-%d %H:%M'))
    
    # 1. Load names
    print("[1/4] 加载股票名称...")
    names = get_stock_names()
    print("  → %d 只" % len(names))
    
    # 2. Get stock list
    print("[2/4] 加载股票列表...")
    entity_ids = get_entity_ids_from_text()
    print("  → %d 只待扫描" % len(entity_ids))
    if not entity_ids:
        print("  无数据")
        return
    
    # 3. Compute & filter
    print("[3/4] 计算 ZenFactor + 过滤信号...")
    signals = compute_and_filter(entity_ids, names)
    print("  → %d 只有信号" % len(signals))
    
    if not signals:
        print("\n⚠️ 今日无信号")
        return
    
    # 4. Write to DB
    print("[4/4] 写入 signals DB...")
    trade_date = datetime.now().strftime("%Y-%m-%d")
    
    conn = sqlite3.connect(SIGNALS_DB)
    inserted = 0
    
    for s in signals:
        try:
            conn.execute("""
                INSERT OR REPLACE INTO daily_signals
                (trade_date, stock_code, stock_name, exchange,
                 current_price, high, low, volume, amount,
                 strength, signal_type, data_source)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                trade_date, s['code'], s['name'], s['exchange'],
                s['close'], s['high'], s['low'],
                s['volume'], s['amount'],
                s['strength'], s['signal_type'], 'zen_factor'
            ))
            inserted += 1
        except Exception as e:
            pass
    
    conn.commit()
    conn.close()
    print("  ✅ %d 条写入完成" % inserted)
    
    # Preview
    print("\n📋 Top 10:")
    conn = sqlite3.connect(SIGNALS_DB)
    rows = conn.execute("""
        SELECT stock_code, stock_name, current_price, strength
        FROM daily_signals WHERE trade_date = ?
        ORDER BY strength DESC LIMIT 10
    """, (trade_date,)).fetchall()
    conn.close()
    
    if rows:
        print("  %-8s %-8s %8s %6s" % ('代码','名称','价格','力度'))
        print("  " + "-"*35)
        for r in rows:
            code, name, price, st = r
            name_s = (name or '')[:8]
            price_s = "%.2f" % price if price else "-"
            print("  %-8s %-8s %8s %.4f" % (code, name_s, price_s, st))

if __name__ == "__main__":
    main()
