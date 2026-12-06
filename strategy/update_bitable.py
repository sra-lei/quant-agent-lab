#!/usr/bin/env python3
"""往已有的多维表格添加字段和写入数据（不需要OAuth）"""
import json, os, sqlite3, sys
import requests

TOKEN_FILE = os.path.expanduser("~/zvt-home/.feishu_token.json")
APP_TOKEN = "I9qPbyi2EaSVdcsmtXxc71dOnNf"  # 上次创建成功的

def get_token():
    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE) as f:
            data = json.load(f)
        return data.get("access_token", "")
    return ""

def main():
    token = get_token()
    if not token:
        print("❌ 未找到token，先执行 feishu_oauth.py 获取")
        return
    
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    base_url = "https://open.feishu.cn/open-apis/bitable/v1/apps/%s" % APP_TOKEN
    
    # Check token validity
    r = requests.get(base_url + "/tables", headers=headers)
    if r.json().get("code") != 0:
        print("❌ Token可能已过期，请重新执行 feishu_oauth.py 获取新token")
        print("   %s" % r.json().get("msg", ""))
        return
    
    tables = r.json().get("data", {}).get("items", [])
    if tables:
        table_id = tables[0]["table_id"]
        print("✅ 找到现有表格: %s" % table_id)
    else:
        print("❌ 无表格")
        return
    
    # Read data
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
    conn.close()
    
    # Check existing fields
    r = requests.get(base_url + "/tables/%s/fields" % table_id, headers=headers)
    existing_fields = {f["field_name"] for f in r.json().get("data", {}).get("items", [])}
    print("现有字段: %s" % ", ".join(existing_fields))
    
    # Create needed fields
    needed = [
        ("日期", 5), ("代码", 1), ("名称", 1), ("交易所", 1),
        ("行业", 1), ("概念", 1), ("收盘价", 2), ("最高", 2),
        ("最低", 2), ("开盘价", 2), ("昨收", 2), ("涨跌幅", 2),
        ("成交量", 2), ("成交额", 2), ("力度", 2), ("信号类型", 1), ("数据源", 1),
    ]
    for fname, ftype in needed:
        if fname not in existing_fields:
            r = requests.post(base_url + "/tables/%s/fields" % table_id, headers=headers,
                              json={"field_name": fname, "type": ftype})
            if r.json().get("code") == 0:
                print("  ✅ 创建字段: %s" % fname)
            else:
                print("  ⚠️ %s: %s" % (fname, r.json().get("msg", "")))
    
    # Insert data
    print("\n写入 %d 条数据..." % len(rows))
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
        r = requests.post(
            base_url + "/tables/%s/records" % table_id,
            headers=headers, json={"fields": fields})
        if r.json().get("code") == 0:
            inserted += 1
    
    print("✅ 写入 %d 条数据完成" % inserted)
    print("\n多维表格: https://bytedance.feishu.cn/base/%s" % APP_TOKEN)

if __name__ == "__main__":
    main()
