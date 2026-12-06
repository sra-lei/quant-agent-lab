"""补全科创(688)与北交(920)的历史日线到不复权库。

只写 `em_stock_1d_kdata`（不复权），因为总览统计只需要 change_pct / 成交额；
后复权表与因子库是给选股用的，而选股本来就要排除这两类，不需要补。

日志纪律：进度只走 stderr；外层务必 `> /dev/null 2>> 日志`，避免把大批量输出写进磁盘。
"""
from __future__ import annotations

import os
import sqlite3
import sys
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/home/ubuntu/quant-agent-lab/backend")

from app.repo import fuyao  # noqa: E402

CST = timezone(timedelta(hours=8))
KDATA = "/home/ubuntu/zvt-home/data/em/em_stock_1d_kdata.db"
META = "/home/ubuntu/zvt-home/data/em/em_stock_meta.db"

START = datetime(2020, 1, 2, tzinfo=CST)
# 多取 15 天，只为算出 2020-01-02 当天的涨跌幅
FETCH_START = START - timedelta(days=15)
FETCH_END = datetime.now(CST)


def log(msg: str) -> None:
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def entity_of(ticker: str, exchange: str) -> str:
    ex = {"SH": "sh", "SZ": "sz", "BJ": "bj"}.get(exchange.upper(), exchange.lower())
    return f"stock_{ex}_{ticker}"


def ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def main() -> None:
    snap = fuyao._get("/api/meta/tickers/list",
                      {"asset_type": "a-share", "limit": 10000, "offset": 0}, kind="static")
    all_items = snap.get("item") or []
    log(f"复要 A 股清单 {len(all_items)} 只")

    targets = [i for i in all_items if str(i.get("ticker", ""))[:3] in ("688", "920")]
    log(f"科创+北交 {len(targets)} 只")

    conn = sqlite3.connect(KDATA)
    done = {r[0] for r in conn.execute(
        "SELECT DISTINCT code FROM stock_1d_kdata WHERE code LIKE '688%' OR code LIKE '920%'")}
    todo = [t for t in targets if str(t["ticker"]) not in done]
    limit = int(os.environ.get("SYNC_LIMIT") or 0)
    if limit:
        todo = todo[:limit]
        log(f"【试跑】只处理前 {limit} 只")
    log(f"已存在 {len(done)} 只，待补 {len(todo)} 只")

    ok = fail = rows_total = 0
    failures: list[str] = []
    t0 = time.time()

    for idx, item in enumerate(todo, 1):
        ticker, name, exchange = str(item["ticker"]), str(item.get("name") or ""), str(item.get("exchange") or "")
        entity = entity_of(ticker, exchange)
        try:
            bars = fuyao.prices_historical(item["thscode"], ms(FETCH_START), ms(FETCH_END), adjust="none")
        except fuyao.FuyaoError as exc:
            fail += 1
            failures.append(f"{ticker}: {exc}")
            continue

        rows = []
        prev_close = None
        for b in bars:
            ts = b.get("date_ms")
            close = b.get("close_price")
            if not ts or close is None:
                continue
            day = datetime.fromtimestamp(ts / 1000, tz=CST)
            if day < START:
                prev_close = float(close)
                continue
            chg = ((float(close) / prev_close - 1) * 100) if prev_close else 0.0
            prev_close = float(close)
            day_str = day.strftime("%Y-%m-%d 00:00:00")
            rows.append((
                0, 0, "em", ticker, name, "1d",
                b.get("open_price"), float(close), b.get("high_price"), b.get("low_price"),
                b.get("volume"), b.get("turnover"), round(chg, 4), 0.0,
                f"{entity}_{day.strftime('%Y%m%d')}", entity, day_str,
            ))

        if rows:
            conn.executemany(
                "INSERT OR REPLACE INTO stock_1d_kdata "
                "(is_limit_up,is_limit_down,provider,code,name,level,open,close,high,low,"
                " volume,turnover,change_pct,turnover_rate,id,entity_id,timestamp) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            conn.commit()
            rows_total += len(rows)
            ok += 1
        else:
            fail += 1
            failures.append(f"{ticker}: 无数据")

        if idx % 50 == 0 or idx == len(todo):
            elapsed = time.time() - t0
            log(f"进度 {idx}/{len(todo)}｜成功 {ok} 失败 {fail}｜{rows_total} 行｜{elapsed:.0f}s")

    # 元数据补名称
    log("写入元数据 stock 表 …")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")
    mconn = sqlite3.connect(META)
    meta_rows = []
    for item in targets:
        ticker = str(item["ticker"])
        ex = {"SH": "sh", "SZ": "sz", "BJ": "bj"}.get(str(item.get("exchange", "")).upper(), "sz")
        entity = f"stock_{ex}_{ticker}"
        meta_rows.append(("stock", ex, ticker, str(item.get("name") or ""),
                          entity, entity, now))
    mconn.executemany(
        "INSERT OR REPLACE INTO stock "
        "(entity_type,exchange,code,name,id,entity_id,timestamp) VALUES (?,?,?,?,?,?,?)",
        meta_rows)
    mconn.commit()
    mconn.close()

    log(f"完成｜成功 {ok} 只 / 失败 {fail} 只｜新增 {rows_total} 行｜耗时 {time.time()-t0:.0f}s")
    if failures:
        log("失败样例: " + "; ".join(failures[:5]))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 只，用于试跑")
    args = ap.parse_args()
    if args.limit:
        os.environ["SYNC_LIMIT"] = str(args.limit)
    main()
