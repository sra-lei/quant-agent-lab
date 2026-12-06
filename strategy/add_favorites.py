#!/usr/bin/env python3
"""批量添加自选股到 TradingAgents-CN"""
import requests, json, sqlite3, os

BASE = "http://localhost"
s = requests.Session()

# Login
r = s.post(BASE + "/api/auth/login", json={"username": "admin", "password": "20260701"})
print("登录:", r.status_code, r.json().get("message", ""))
token = r.json().get("data", {}).get("access_token", "")
s.headers.update({"Authorization": f"Bearer {token}"})

# Get current favorites
r = s.get(BASE + "/api/favorites/")
existing = {f["stock_code"] for f in r.json().get("data", [])}
print("现有自选: %d 只" % len(existing))
for f in r.json().get("data", []):
    print("  %s %s" % (f["stock_code"], f.get("stock_name", "")))

# Stocks to add from DB
db = os.path.expanduser("~/zvt-home/trade_signals.db")
conn = sqlite3.connect(db)
stocks = conn.execute("""
    SELECT stock_code, stock_name FROM daily_signals 
    WHERE trade_date = '2026-07-10' ORDER BY strength DESC
""").fetchall()
conn.close()

print()
print("待添加: %d 只 (去重后: %d)" % (len(stocks), len([s for s in stocks if s[0] not in existing])))

added = 0
for code, name in stocks:
    if code in existing:
        continue
    r = s.post(BASE + "/api/favorites/", json={
        "stock_code": code,
        "stock_name": name or "",
        "market": "A股",
    })
    if r.json().get("success"):
        added += 1
    else:
        msg = r.json().get("message", "")
        if "already" in msg.lower():
            existing.add(code)
        else:
            print("  ❌ %s: %s" % (code, msg))

print()
print("✅ 新增 %d 只自选股" % added)
print("现在共有: %d 只" % (len(existing) + added))
