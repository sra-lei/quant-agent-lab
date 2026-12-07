"""同步指数日线到本地库（沪深300 / 中证500 / 上证指数 / 深证成指 / 创业板指）。

数据源：东方财富 push2his（不复权），一次拉近 N 年，按日 upsert。
落库：~/zvt-home/data/em/em_index_1d_kdata.db 的 index_1d_kdata 表。

跑法：python3 strategy/sync_index_kline.py [--days 800]
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import urllib.request
from datetime import datetime

DB = os.path.expanduser("~/zvt-home/data/em/em_index_1d_kdata.db")

#: (东财 secid, 代码, 名称)  secid: 1=沪市 0=深市
INDICES = [
    ("1.000300", "000300", "沪深300"),
    ("1.000905", "000905", "中证500"),
    ("1.000001", "000001", "上证指数"),
    ("0.399001", "399001", "深证成指"),
    ("0.399006", "399006", "创业板指"),
]

URL = (
    "https://push2his.eastmoney.com/api/qt/stock/kline/get"
    "?secid={secid}&fields1=f1,f2,f3&fields2=f51,f52,f53,f54,f55,f56"
    "&klt=101&fqt=0&end=20500101&lmt={lmt}"
)


def fetch(secid: str, lmt: int) -> list[tuple]:
    req = urllib.request.Request(URL.format(secid=secid, lmt=lmt), headers={
        "User-Agent": "Mozilla/5.0",
        "Referer": "https://quote.eastmoney.com/",
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.loads(r.read().decode())
    data = body.get("data") or {}
    rows = []
    for line in data.get("klines") or []:
        parts = line.split(",")
        if len(parts) < 6:
            continue
        d, o, c, h, lo, v = parts[:6]
        rows.append((d, float(o), float(h), float(lo), float(c), float(v)))
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=800)
    args = ap.parse_args()

    os.makedirs(os.path.dirname(DB), exist_ok=True)
    conn = sqlite3.connect(DB)
    # 表已存在（zvt 风格 schema：provider/code/name/level/.../id/entity_id/timestamp），
    # 不再自建表，直接按 id upsert 写进去
    cols = {r[1] for r in conn.execute("PRAGMA table_info(index_1d_kdata)")}
    if "entity_id" not in cols:
        raise SystemExit("index_1d_kdata 结构与预期不符，停止写入")

    summary = []
    for secid, code, name in INDICES:
        try:
            rows = fetch(secid, args.days)
        except Exception as exc:  # noqa: BLE001 — 单个指数失败不影响其它
            summary.append({"code": code, "name": name, "error": f"{type(exc).__name__}: {exc}"})
            continue
        if not rows:
            summary.append({"code": code, "name": name, "error": "返回为空"})
            continue
        ex = "sh" if secid.startswith("1.") else "sz"
        payload = []
        for d, o, h, lo, c, v in rows:
            eid = f"index_{ex}_{code}"
            payload.append({
                "provider": "eastmoney", "code": code, "name": name, "level": "1d",
                "open": o, "close": c, "high": h, "low": lo, "volume": v,
                "turnover": None, "change_pct": None, "turnover_rate": None,
                "id": f"{eid}_{d}", "entity_id": eid, "timestamp": f"{d} 00:00:00",
            })
        conn.executemany(
            "INSERT INTO index_1d_kdata (provider, code, name, level, open, close, high, low, "
            "volume, turnover, change_pct, turnover_rate, id, entity_id, timestamp) "
            "VALUES (:provider,:code,:name,:level,:open,:close,:high,:low,:volume,:turnover,"
            ":change_pct,:turnover_rate,:id,:entity_id,:timestamp) "
            "ON CONFLICT(id) DO UPDATE SET open=excluded.open, high=excluded.high, low=excluded.low, "
            "close=excluded.close, volume=excluded.volume",
            payload,
        )
        summary.append({
            "code": code, "name": name, "rows": len(rows),
            "from": rows[0][0], "to": rows[-1][0], "last_close": rows[-1][4],
        })
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM index_1d_kdata").fetchone()[0]
    conn.close()
    print(json.dumps({"db": DB, "total_rows": total, "fetched_at": datetime.now().isoformat(timespec="seconds"),
                      "indices": summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
