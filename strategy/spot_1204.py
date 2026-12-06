import warnings, os
warnings.filterwarnings('ignore')
import akshare as ak

codes = ['301261', '603112', '002708', '300717']
for c in codes:
    try:
        d = ak.stock_zh_a_hist(symbol=c, period='daily', start_date='20261201', end_date='20261204', adjust='')
        print(c, d.drop(columns=[x for x in ['振幅', '涨跌幅', '涨跌额', '换手率'] if x in d.columns]).to_string(index=False))
    except Exception as e:
        print(c, 'ERR', str(e)[:100])

# cleanup big log
for p in ['/home/ubuntu/.hermes/profiles/quant/cache/scratch/d1204/scan.log',
          '/home/ubuntu/.hermes/profiles/quant/cache/scratch/d1204/detail.log']:
    try:
        sz = os.path.getsize(p); os.remove(p); print('removed', p, round(sz / 1e6, 1), 'MB')
    except Exception as e:
        print('skip', p, e)
