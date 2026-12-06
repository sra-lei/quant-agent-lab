import akshare as ak
df = ak.stock_zh_index_daily(symbol='sh000001')
df['date'] = df['date'].astype(str).str[:10]
d = df[df['date'] <= '2026-11-18'].tail(21)
prev20 = d.iloc[-21:-1]
print("上证 20日(不含11-18) 收盘低 %.2f / 盘中低 %.2f" % (prev20['close'].min(), prev20['low'].min()))
print("上证 11-18 收 %.2f 盘中低 %.2f" % (d.iloc[-1]['close'], d.iloc[-1]['low']))
df6 = ak.stock_zh_index_daily(symbol='sz399006')
df6['date'] = df6['date'].astype(str).str[:10]
e = df6[df6['date'] <= '2026-11-18'].tail(21)
p20 = e.iloc[-21:-1]
print("创业板 20日(不含11-18) 收盘低 %.2f / 盘中低 %.2f" % (p20['close'].min(), p20['low'].min()))
print("创业板 11-18 收 %.2f 盘中低 %.2f" % (e.iloc[-1]['close'], e.iloc[-1]['low']))
