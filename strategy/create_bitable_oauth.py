#!/usr/bin/env python3
"""Feishu OAuth callback server + Bitable creator."""
import json, os, sys, sqlite3, threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import os as _os
try:
    from dotenv import load_dotenv as _load_dotenv
    _load_dotenv(_os.path.expanduser("~/zvt-home/.env"))
except Exception:
    pass

APP_ID = _os.environ.get("FEISHU_APP_ID", "")
APP_SECRET = _os.environ.get("FEISHU_APP_SECRET", "")
REDIRECT_PORT = 18888
PUBLIC_IP = "119.91.103.179"
REDIRECT_URI = "http://%s/callback" % PUBLIC_IP

auth_code = []
event = threading.Event()

class CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        if parsed.path == "/callback":
            code = params.get("code", [None])[0]
            if code:
                auth_code.append(code)
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"<html><body><h3>\u2705 \u6388\u6743\u6210\u529f\uff01\u53ef\u4ee5\u5173\u95ed\u6b64\u9875\u9762</h3></body></html>")
                event.set()
            else:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(b"Missing code")
        else:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<html><body><h3>Feishu OAuth Callback Server</h3></body></html>")
    def log_message(self, format, *args):
        pass

def main():
    oauth_url = "https://open.feishu.cn/open-apis/authen/v1/index?app_id=%s&redirect_uri=%s&scope=bitable:app,base:app:create&state=create_bitable" % (APP_ID, REDIRECT_URI)
    print("=" * 60)
    print("1. \u70b9\u8fd9\u4e2a\u94fe\u63a5\u6388\u6743 Feishu \u5e94\u7528\uff1a")
    print("\n  " + oauth_url + "\n")
    print("2. \u6388\u6743\u5b8c\u6210\u540e\u4f1a\u81ea\u52a8\u56de\u8c03")
    print("=" * 60)

    server = HTTPServer(("0.0.0.0", REDIRECT_PORT), CallbackHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()

    if not event.wait(timeout=120):
        print("\u23f0 \u7b49\u5f85\u8d85\u65f6")
        server.shutdown()
        return

    code = auth_code[0]
    print("\u2705 \u6536\u5230\u6388\u6743\u7801")
    server.shutdown()

    import requests
    r = requests.post("https://open.feishu.cn/open-apis/authen/v1/access_token", json={
        "grant_type": "authorization_code", "code": code,
        "app_id": APP_ID, "app_secret": APP_SECRET, "redirect_uri": REDIRECT_URI,
    })
    data = r.json()
    if data.get("code") != 0:
        print("\u274c \u6362\u53d6token\u5931\u8d25: %s" % data.get("msg", ""))
        return
    user_token = data["data"]["access_token"]
    print("\u2705 \u83b7\u53d6\u5230 user_access_token")
    print()

    headers = {"Authorization": "Bearer " + user_token, "Content-Type": "application/json"}

    # Create Bitable
    print("=== \u521b\u5efa\u591a\u7ef4\u8868\u683c ===")
    r = requests.post("https://open.feishu.cn/open-apis/bitable/v1/apps", headers=headers, json={"name": "\u7f20\u8bba\u4fe1\u53f7\u76d1\u63a7"})
    d = r.json()
    print("  \u54cd\u5e94: code=%s msg=%s" % (d.get("code"), d.get("msg", "")))
    if d.get("code") != 0:
        print("  \u274c %s" % d.get("msg", ""))
        if d.get("code") == 99991668:
            print("  \u2192 token\u53ef\u80fd\u5df2\u8fc7\u671f\uff0c\u8bf7\u91cd\u65b0\u6388\u6743")
        return
    app_token = d.get("data", {}).get("app", {}).get("app_token", "")
    default_table_id = d.get("data", {}).get("app", {}).get("default_table_id", "")
    if not app_token:
        print("  ❌ 无app_token, data=%s" % str(d.get("data", ""))[:200])
        return
    print("  ✅ app_token=%s  default_table_id=%s" % (app_token, default_table_id))

    # Add fields to default table
    print("\n=== 创建字段 ===")
    fields_def = [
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
    for f in fields_def:
        r = requests.post(
            "https://open.feishu.cn/open-apis/bitable/v1/apps/%s/tables/%s/fields" % (app_token, default_table_id),
            headers=headers, json=f)
        d = r.json()
        if d.get("code") != 0:
            print("  ⚠️ %s: %s" % (f["field_name"], d.get("msg", "")))
        else:
            print("  ✅ %s" % f["field_name"])
    
    table_id = default_table_id

    # Insert data
    print("\n=== \u5199\u5165\u6570\u636e ===")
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
    print("  \u2192 %d \u6761\u6570\u636e" % len(rows))

    inserted = 0
    for row_data in rows:
        fields = {
            "\u65e5\u671f": int(str(row_data[0]).replace("-", "")),
            "\u4ee3\u7801": str(row_data[1] or ""),
            "\u540d\u79f0": str(row_data[2] or ""),
            "\u4ea4\u6613\u6240": str(row_data[3] or ""),
            "\u884c\u4e1a": str(row_data[4] or ""),
            "\u6982\u5ff5": str(row_data[5] or ""),
            "\u6536\u76d8\u4ef7": float(row_data[6]) if row_data[6] else 0,
            "\u6700\u9ad8": float(row_data[7]) if row_data[7] else 0,
            "\u6700\u4f4e": float(row_data[8]) if row_data[8] else 0,
            "\u5f00\u76d8\u4ef7": float(row_data[9]) if row_data[9] else 0,
            "\u6628\u6536": float(row_data[10]) if row_data[10] else 0,
            "\u6da8\u8dcc\u5e45": round(float(row_data[11]), 4) if row_data[11] else 0,
            "\u6210\u4ea4\u91cf": float(row_data[12]) if row_data[12] else 0,
            "\u6210\u4ea4\u989d": float(row_data[13]) if row_data[13] else 0,
            "\u529b\u5ea6": round(float(row_data[14]), 4) if row_data[14] else 0,
            "\u4fe1\u53f7\u7c7b\u578b": str(row_data[15] or ""),
            "\u6570\u636e\u6e90": str(row_data[16] or ""),
        }
        r = requests.post("https://open.feishu.cn/open-apis/bitable/v1/apps/%s/tables/%s/records" % (app_token, table_id), headers=headers, json={"fields": fields})
        if r.json().get("code") == 0:
            inserted += 1

    print("  \u2705 %d \u6761\u6570\u636e\u5199\u5165\u5b8c\u6210" % inserted)
    print("\n\u2705 \u5b8c\u6210!")
    print("  \u591a\u7ef4\u8868\u683c: https://bytedance.feishu.cn/base/%s" % app_token)

if __name__ == "__main__":
    main()
