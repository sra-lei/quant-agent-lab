#!/usr/bin/env python3
"""构建 股票→行业 映射表(申万一级行业,一次性/可重跑)
1. sw_index_first_info → 31 个申万一级行业(代码+名称)
2. index_component_sw → 每个行业成分股
3. 存 em_stock_meta.db 的 stock_industry(code, industry=申万一级, main_tag=申万一级)
覆盖全A股(~5300只),比新浪49板块更准更全
"""
import warnings, os, sqlite3, time
warnings.filterwarnings('ignore')
import akshare as ak

DB = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')

def main():
    print("[1/3] 拉取申万一级行业列表...")
    inds = ak.sw_index_first_info()  # 行业代码/行业名称/成份个数...
    codes = [str(c).replace('.SI', '') for c in inds['行业代码']]
    names = inds['行业名称'].tolist()
    print(f"  共 {len(codes)} 个行业: {names[:8]}...")

    print("[2/3] 拉取各行业成分股...")
    code2ind = {}
    for i, (code, name) in enumerate(zip(codes, names)):
        try:
            cons = ak.index_component_sw(symbol=code)
            for sc in cons['证券代码'].astype(str).str.zfill(6):
                code2ind.setdefault(sc, name)
        except Exception as e:
            print(f"  ⚠️ {name}({code}) 失败: {str(e)[:50]}")
        if (i + 1) % 10 == 0:
            print(f"  进度 {i+1}/{len(codes)} | 已映射 {len(code2ind)} 只")
        time.sleep(0.1)
    print(f"  完成! 映射 {len(code2ind)} 只股票")

    print("[3/3] 写入 stock_industry 表(整体替换)...")
    conn = sqlite3.connect(DB)
    conn.execute("""CREATE TABLE IF NOT EXISTS stock_industry (
        code TEXT PRIMARY KEY, industry TEXT, main_tag TEXT)""")
    conn.execute("DELETE FROM stock_industry")
    rows = [(c, ind, ind) for c, ind in code2ind.items()]
    conn.executemany("INSERT OR REPLACE INTO stock_industry VALUES (?,?,?)", rows)
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM stock_industry").fetchone()[0]
    print(f"  ✅ stock_industry: {n} 行")
    for c in ['000921', '002174', '600129', '300871', '600882', '002468']:
        r = conn.execute("SELECT * FROM stock_industry WHERE code=?", (c,)).fetchone()
        print(f"  {c}: {r}")
    conn.close()

if __name__ == '__main__':
    main()
