import warnings; warnings.filterwarnings('ignore')
import akshare as ak, pandas as pd
ths = ak.stock_board_industry_summary_ths()
ths['涨跌幅'] = pd.to_numeric(ths['涨跌幅'], errors='coerce')
r = ths[ths['板块'].str.contains('食品|饮料|包装|家居|纺织|家电', na=False)]
print(r[['板块','涨跌幅','上涨家数','下跌家数']].to_string(index=False))
