import os
targets = [
    "/home/ubuntu/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db.bak.20261202_205527",
    "/home/ubuntu/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db.bak.20261203_164548",
]
for t in targets:
    try:
        sz = os.path.getsize(t)
        os.remove(t)
        print("removed", t, round(sz / 1e6, 1), "MB")
    except Exception as e:
        print("skip", t, e)
