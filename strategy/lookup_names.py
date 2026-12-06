import sqlite3, os
meta = os.path.expanduser('~/zvt-home/data/em/em_stock_meta.db')
conn = sqlite3.connect(meta)

# 查名称
eids = [
    'stock_sh_600030','stock_sh_600105','stock_sh_600118','stock_sh_600150',
    'stock_sh_600160','stock_sh_600172','stock_sh_600183','stock_sh_600206',
    'stock_sh_600276','stock_sh_600378','stock_sh_600460','stock_sh_600487',
    'stock_sh_600498','stock_sh_600519','stock_sh_600522','stock_sh_600549',
    'stock_sh_600584','stock_sh_600601','stock_sh_600641','stock_sh_600703',
    'stock_sh_600707','stock_sh_601138','stock_sh_601318','stock_sh_601869',
    'stock_sh_601899','stock_sh_601991','stock_sh_603005','stock_sh_603019',
    'stock_sh_603083','stock_sh_603259','stock_sh_603629','stock_sh_603986',
    'stock_sh_603993','stock_sz_000021','stock_sz_000063','stock_sz_000066',
    'stock_sz_000636','stock_sz_000657','stock_sz_000725','stock_sz_000938',
    'stock_sz_000977','stock_sz_000988','stock_sz_001309','stock_sz_002008',
    'stock_sz_002050','stock_sz_002080','stock_sz_002129','stock_sz_002156',
    'stock_sz_002185','stock_sz_002281','stock_sz_002354','stock_sz_002371',
    'stock_sz_002384','stock_sz_002407','stock_sz_002409','stock_sz_002428',
    'stock_sz_002463','stock_sz_002475','stock_sz_002594','stock_sz_002600',
    'stock_sz_002636','stock_sz_002709','stock_sz_002747','stock_sz_002837',
    'stock_sz_002851','stock_sz_002916','stock_sz_002938','stock_sz_300033',
    'stock_sz_300054','stock_sz_300059','stock_sz_300136','stock_sz_300223',
    'stock_sz_300274','stock_sz_300308','stock_sz_300346','stock_sz_300390',
    'stock_sz_300394','stock_sz_300398','stock_sz_300418','stock_sz_300433',
    'stock_sz_300475','stock_sz_300476','stock_sz_300604','stock_sz_300666',
    'stock_sz_300750','stock_sz_300857','stock_sz_301217','stock_sz_301308',
    'stock_sz_301526'
]

for eid in eids:
    r = conn.execute("SELECT code, name FROM stock WHERE entity_id=?", (eid,)).fetchone()
    if r:
        print(f"{r[0]:>8s} {r[1]}")
conn.close()
