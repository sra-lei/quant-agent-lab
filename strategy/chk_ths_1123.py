import warnings; warnings.filterwarnings('ignore')
import akshare as ak, pandas as pd
ths = ak.stock_board_industry_summary_ths()
ths['涨跌幅'] = pd.to_numeric(ths['涨跌幅'], errors='coerce')
want = ['食品加工','食品饮料','电子元件','元件','电力设备','电网设备','电机','自动化设备','半导体','光学光电子','消费电子','影视院线','游戏','贵金属','医疗器械','医疗服务']
for w in want:
    r = ths[ths['板块'].str.contains(w, na=False)]
    for _, x in r.iterrows():
        print(f"{x['板块']:12s} {x['涨跌幅']:+6.2f}%  涨{x['上涨家数']}/跌{x['下跌家数']}  领涨 {x['领涨股']} {x['领涨股-涨跌幅']}%")
