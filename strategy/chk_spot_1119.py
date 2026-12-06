import warnings; warnings.filterwarnings('ignore')
import time, akshare as ak
t0 = time.time()
try:
    df = ak.stock_zh_a_spot()
    print("rows:", len(df), "cols:", list(df.columns)[:12], "elapsed: %.1fs" % (time.time()-t0), flush=True)
    print(df.head(3).to_string(), flush=True)
except Exception as e:
    print("FAIL after %.1fs: %r" % (time.time()-t0, e), flush=True)
