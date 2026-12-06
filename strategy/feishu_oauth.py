#!/usr/bin/env python3
"""只做OAuth授权，获取并保存user_access_token供后续使用"""
import json, threading, os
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
TOKEN_FILE = os.path.expanduser("~/zvt-home/.feishu_token.json")

auth_code = []
event = threading.Event()

class Handler(BaseHTTPRequestHandler):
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
                self.wfile.write(b"<html><body><h3>\u2705 \u6388\u6743\u6210\u529f\uff01</h3></body></html>")
                event.set()
            else:
                self.send_response(400); self.end_headers(); self.wfile.write(b"Missing code")
        else:
            self.send_response(200); self.end_headers()
            self.wfile.write(b"<html><body><h3>Feishu OAuth Server</h3></body></html>")
    def log_message(self, *args): pass

def get_fresh_token():
    """Interactive OAuth - user clicks link once"""
    url = "https://open.feishu.cn/open-apis/authen/v1/index?app_id=%s&redirect_uri=http://119.91.103.179/callback&scope=bitable:app,base:app:create&state=create_bitable" % APP_ID
    print("\u70b9\u8fd9\u4e2a\u94fe\u63a5\u6388\u6743\uff1a\n  " + url + "\n")
    
    server = HTTPServer(("0.0.0.0", 18888), Handler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    if not event.wait(timeout=120):
        print("\u8d85\u65f6"); server.shutdown(); return None
    code = auth_code[0]; server.shutdown()
    
    import requests
    r = requests.post("https://open.feishu.cn/open-apis/authen/v1/access_token", json={
        "grant_type": "authorization_code", "code": code,
        "app_id": APP_ID, "app_secret": APP_SECRET, "redirect_uri": "http://119.91.103.179/callback",
    })
    data = r.json()
    if data.get("code") != 0:
        print("\u274c %s" % data.get("msg")); return None
    
    token = data["data"]["access_token"]
    refresh = data["data"].get("refresh_token", "")
    expires = data["data"].get("expires_in", 7200)
    
    # Save token
    with open(TOKEN_FILE, "w") as f:
        json.dump({"access_token": token, "refresh_token": refresh, "expires_at": expires}, f)
    print("\u2705 Token\u5df2\u4fdd\u5b58\u5230 %s (\u6709\u6548\u671f%d\u79d2)" % (TOKEN_FILE, expires))
    return token

if __name__ == "__main__":
    token = get_fresh_token()
    if token:
        print("user_access_token: " + token[:20] + "...")
