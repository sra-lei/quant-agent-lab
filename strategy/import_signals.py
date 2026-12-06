#!/usr/bin/env python3
"""
每日缠论信号入库 v5
数据源优先级: zvt 因子DB > 文本文件+EM DB
"""
import os, sys, sqlite3, time
from datetime import datetime
sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")
import warnings
warnings.filterwarnings('ignore')

DB_PATH = os.path.expanduser("~/zvt-home/trade_signals.db")
ZEN_RESULT = os.path.expanduser("~/zvt-home/zen_v3_result.txt")
EM_META_DB = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
ZEN_FACTOR_DB = os.path.expanduser("~/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db")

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

def read_from_factor_db(names):
    """从 zvt 因子数据库读取最新信号."""
    print("  [来源] zvt因子DB...")
    
    if not os.path.exists(ZEN_FACTOR_DB):
        print("    DB不存在")
        return None
    
    conn = sqlite3.connect(ZEN_FACTOR_DB)
    cnt = conn.execute("SELECT COUNT(*) FROM stock_1d_zen_factor").fetchone()[0]
    if cnt == 0:
        print("    DB为空")
        conn.close()
        return None
    
    # Get latest timestamp
    latest_ts = conn.execute("SELECT MAX(timestamp) FROM stock_1d_zen_factor").fetchone()[0]
    print("    数据日期: %s, %d 条" % (latest_ts, cnt))
    
    # Get entities with bi_di (底分型) signals and fenxing_power
    rows = conn.execute("""
        SELECT entity_id, close, high, low, volume, turnover,
               bi_di, bi_ding, fenxing_power,
               merge_zhongshu, current_direction, current_slope,
               timestamp
        FROM stock_1d_zen_factor
        WHERE timestamp = ? AND bi_di = 1
        ORDER BY fenxing_power DESC
    """, (latest_ts,)).fetchall()
    
    if not rows:
        # If no bi_di on latest date, get the latest record per entity
        print("    最新日期无底分型信号, 获取最近数据...")
        rows = conn.execute("""
            SELECT entity_id, close, high, low, volume, turnover,
                   bi_di, bi_ding, fenxing_power,
                   merge_zhongshu, current_direction, current_slope,
                   timestamp
            FROM stock_1d_zen_factor
            WHERE fenxing_power IS NOT NULL AND fenxing_power > 0
            ORDER BY timestamp DESC
        """).fetchall()
        
        # Deduplicate by entity_id (take latest)
        seen = set()
        deduped = []
        for r in rows:
            eid = r[0]
            if eid not in seen:
                seen.add(eid)
                deduped.append(r)
        rows = deduped
    
    conn.close()
    
    # Format results
    results = []
    for r in rows:
        eid = r[0]
        # Extract code from entity_id: stock_sh_600584 -> 600584
        if eid.startswith("stock_sh_"):
            code = eid.replace("stock_sh_", "")
            exchange = "sh"
        elif eid.startswith("stock_sz_"):
            code = eid.replace("stock_sz_", "")
            exchange = "sz"
        else:
            continue
        
        fenxing_power = r[7] if len(r) > 7 else 0
        if fenxing_power is None:
            continue
        
        results.append({
            'code': code, 'exchange': exchange, 'entity_id': eid,
            'name': names.get(code, ''),
            'close': r[1], 'high': r[2], 'low': r[3],
            'volume': r[4], 'amount': r[5],
            'bi_di': r[6], 'bi_ding': r[7] if len(r) > 7 else None,
            'strength': fenxing_power,
            'merge_zhongshu': r[9] if len(r) > 9 else None,
            'current_direction': r[10] if len(r) > 10 else None,
            'timestamp': r[12] if len(r) > 12 else None,
        })
    
    return results

def read_from_text_file(names):
    """从文本文件 + EM K线库读取（回退方案）."""
    print("  [来源] 文本文件+EM DB...")
    
    EM_KLINE_DB = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")
    
    # Parse text file
    stocks = []
    with open(ZEN_RESULT) as f:
        for line in f:
            if "力度:" not in line:
                continue
            parts = line.strip().split("|")
            if len(parts) != 2:
                continue
            sid = parts[0].strip()
            s = parts[1].replace("力度:", "").strip()
            try:
                strength = float(s)
            except:
                continue
            if sid.startswith("stock_sh_"):
                stocks.append((sid.replace("stock_sh_", ""), "sh", strength, sid))
            elif sid.startswith("stock_sz_"):
                stocks.append((sid.replace("stock_sz_", ""), "sz", strength, sid))
    
    if not stocks:
        return None
    
    # Load K-line data
    kline = {}
    if os.path.exists(EM_KLINE_DB):
        conn = sqlite3.connect(EM_KLINE_DB)
        for code, exchange, strength, sid in stocks:
            row = conn.execute("""
                SELECT close, high, low, volume, turnover, timestamp
                FROM stock_1d_hfq_kdata 
                WHERE entity_id = ? ORDER BY timestamp DESC LIMIT 1
            """, (sid,)).fetchone()
            if row:
                kline[sid] = {
                    'close': row[0], 'high': row[1], 'low': row[2],
                    'volume': row[3], 'amount': row[4], 'ts': row[5],
                }
        conn.close()
    
    results = []
    for code, exchange, strength, sid in stocks:
        kd = kline.get(sid, {})
        results.append({
            'code': code, 'exchange': exchange, 'entity_id': sid,
            'name': names.get(code, ''),
            'close': kd.get('close'), 'high': kd.get('high'), 'low': kd.get('low'),
            'volume': kd.get('volume'), 'amount': kd.get('amount'),
            'strength': strength,
            'bi_di': None, 'bi_ding': None,
            'merge_zhongshu': None, 'current_direction': None,
            'timestamp': kd.get('ts'),
        })
    
    return results

def main():
    trade_date = datetime.now().strftime("%Y-%m-%d")
    print("=== \U0001f4ca 缠论信号入库 %s ===\n" % trade_date)
    
    # Load stock names
    print("[1/4] 加载股票名称...")
    names = get_stock_names()
    print("  \u2192 %d 只名称" % len(names))
    
    # Get data
    print("[2/4] 获取信号数据...")
    data = read_from_factor_db(names)
    if data is None:
        data = read_from_text_file(names)
    
    if data is None or len(data) == 0:
        print("  \u26a0\ufe0f 无数据")
        return
    
    print("  \u2192 %d 只信号股" % len(data))
    
    # Write to DB
    print("[3/4] 写入数据库...")
    conn = sqlite3.connect(DB_PATH)
    inserted = 0
    
    for d in data:
        try:
            conn.execute("""
                INSERT OR REPLACE INTO daily_signals
                (trade_date, stock_code, stock_name, exchange,
                 current_price, high, low, volume, amount,
                 strength, signal_type, data_source)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, (
                trade_date, d['code'], d['name'], d['exchange'],
                d['close'], d['high'], d['low'],
                d['volume'], d['amount'],
                d['strength'],
                '底分型', 'zvt_zen' if d.get('bi_di') is not None else 'text_file'
            ))
            inserted += 1
        except Exception as e:
            pass
    
    conn.commit()
    conn.close()
    
    print("  \u2705 %d 条写入完成" % inserted)
    
    # Preview
    print("\n[4/4] Top 10:")
    conn = sqlite3.connect(DB_PATH)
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
    
    print("\n\u2705 数据库: " + DB_PATH)

if __name__ == "__main__":
    main()
