#!/usr/bin/env python3
"""Create Bitable with all daily_signals fields from yesterday's data."""
import json, os, sys, sqlite3
sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")

from lark_oapi import Client, AccessTokenType
from lark_oapi.core.enum import HttpMethod
from lark_oapi.core.model.base_request import BaseRequest
import os as _os
try:
    from dotenv import load_dotenv as _load_dotenv
    _load_dotenv(_os.path.expanduser("~/zvt-home/.env"))
except Exception:
    pass

APP_ID = _os.environ.get("FEISHU_APP_ID", "")
APP_SECRET = _os.environ.get("FEISHU_APP_SECRET", "")
client = Client.builder().app_id(APP_ID).app_secret(APP_SECRET).build()

def req(method, uri, body=None, paths=None):
    http = HttpMethod.GET if method == "GET" else HttpMethod.POST
    b = BaseRequest.builder().http_method(http).uri(uri).token_types({AccessTokenType.TENANT})
    if body: b = b.body(body)
    if paths: b = b.paths(paths)
    r = client.request(b.build())
    raw = getattr(r, "raw", None)
    if raw and hasattr(raw, "content"):
        return json.loads(raw.content)
    return {}

# Step 1: Create Bitable
print("[1/4] 创建多维表格...")
r = req("POST", "/open-apis/bitable/v1/apps", {"name": "缠论信号监控"})
if r.get("code") != 0:
    print("  ❌ %s" % r.get("msg", ""))
    sys.exit(1)
app_token = r.get("data", {}).get("app_token", "")
print("  ✅ 创建成功")

# Step 2: Create table with all fields
print("[2/4] 创建字段...")
# Field type mapping: 1=Text, 2=Number, 5=Date
table_body = {
    "name": "每日信号",
    "fields": [
        {"field_name": "日期", "type": 5},
        {"field_name": "代码", "type": 1},
        {"field_name": "名称", "type": 1},
        {"field_name": "交易所", "type": 1},
        {"field_name": "行业", "type": 1},
        {"field_name": "概念", "type": 1},
        {"field_name": "收盘价", "type": 2},
        {"field_name": "最高", "type": 2},
        {"field_name": "最低", "type": 2},
        {"field_name": "开盘价", "type": 2},
        {"field_name": "昨收", "type": 2},
        {"field_name": "涨跌幅", "type": 2},
        {"field_name": "成交量", "type": 2},
        {"field_name": "成交额", "type": 2},
        {"field_name": "力度", "type": 2},
        {"field_name": "信号类型", "type": 1},
        {"field_name": "数据源", "type": 1},
    ]
}
r = req("POST", "/open-apis/bitable/v1/apps/%s/tables" % app_token, table_body)
if r.get("code") != 0:
    print("  ❌ 建表失败: %s" % r.get("msg", ""))
    sys.exit(1)
table_id = r.get("data", {}).get("table_id", "")
print("  ✅ 17个字段创建完成")

# Step 3: Read data from DB
print("[3/4] 读取数据...")
db = os.path.expanduser("~/zvt-home/trade_signals.db")
conn = sqlite3.connect(db)
rows = conn.execute("""
    SELECT trade_date, stock_code, stock_name, exchange, 
           industry, concept, current_price, high, low, 
           open_price, pre_close, change_pct, volume, amount,
           strength, signal_type, data_source
    FROM daily_signals WHERE trade_date = '2026-07-10'
    ORDER BY strength DESC
""").fetchall()
columns = [d[0] for d in conn.execute("PRAGMA table_info(daily_signals)").fetchall()]
conn.close()
print("  → %d 条信号, %d 个字段" % (len(rows), len(columns)))

# Step 4: Insert records
print("[4/4] 写入数据...")
inserted = 0
for row_data in rows:
    fields = {
        "日期": int(str(row_data[0]).replace("-", "")),
        "代码": str(row_data[1] or ""),
        "名称": str(row_data[2] or ""),
        "交易所": str(row_data[3] or ""),
        "行业": str(row_data[4] or ""),
        "概念": str(row_data[5] or ""),
        "收盘价": float(row_data[6]) if row_data[6] else 0,
        "最高": float(row_data[7]) if row_data[7] else 0,
        "最低": float(row_data[8]) if row_data[8] else 0,
        "开盘价": float(row_data[9]) if row_data[9] else 0,
        "昨收": float(row_data[10]) if row_data[10] else 0,
        "涨跌幅": round(float(row_data[11]), 4) if row_data[11] else 0,
        "成交量": float(row_data[12]) if row_data[12] else 0,
        "成交额": float(row_data[13]) if row_data[13] else 0,
        "力度": round(float(row_data[14]), 4) if row_data[14] else 0,
        "信号类型": str(row_data[15] or ""),
        "数据源": str(row_data[16] or ""),
    }
    r = req("POST", "/open-apis/bitable/v1/apps/%s/tables/%s/records" % (app_token, table_id), {"fields": fields})
    if r.get("code") == 0:
        inserted += 1

print("  ✅ 成功写入 %d 条" % inserted)
print()
print("✅ 完成!")
print("  多维表格: https://bytedance.feishu.cn/base/%s" % app_token)
