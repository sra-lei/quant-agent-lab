#!/usr/bin/env python3
"""重建日线库：后复权(hfq) + 不复权(raw) 双表。

背景
----
原库 `em_stock_1d_hfq_kdata.db` 名为后复权、实际存的是 **前复权(qfq)**：
每次除权，历史价都会整体漂移 → 同一根 K 线今天算和半年后算不一样，
回测不可复现，除权日附近还会出现假巨阴/假巨阳。

本脚本一次性重建两张表：
  em_stock_1d_hfq_kdata  ← adjust='hfq'  给指标用（序列连续、不随除权漂移）
  em_stock_1d_kdata      ← adjust=''     给报价用（真实成交价，止损/买入价必须用它）

为什么不能只留 hfq：茅台 hfq 收盘约 13162，qfq/真实价约 1482。
用 hfq 当"现价/止损/买入价"会整整差 8.9 倍。

日志纪律（重要）
----------------
zvt 的 DataFrame 会打到 stdout（一次全量约 2GB），INFO 走 stderr。
本脚本运行时必须：
    python3 sync_hfq.py > /dev/null 2>> logs/sync_hfq.err
进度全部走 stderr，stdout 直接丢弃 —— 磁盘占用从 2GB 降到 <1MB。

用法
----
    python3 sync_hfq.py --limit 5          # 抽 5 只试跑
    python3 sync_hfq.py                    # 全量（默认 end=20261202）
"""
import argparse
import os
import sqlite3
import sys
import time
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

warnings.filterwarnings("ignore")

import akshare as ak
import pandas as pd

BASE = os.path.expanduser("~/zvt-home/data/em")
META_DB = os.path.join(BASE, "em_stock_meta.db")

#: 生产的库名（换库时用）
HFQ_DB = os.path.join(BASE, "em_stock_1d_hfq_kdata.db")
RAW_DB = os.path.join(BASE, "em_stock_1d_kdata.db")
#: 本次构建到的临时库，验证通过后再 mv 覆盖生产
HFQ_NEW = HFQ_DB + ".new.db"
RAW_NEW = RAW_DB + ".new.db"

#: 盘中不拉当天：未收盘的 bar 会污染历史序列，也会让 hfq 的缩放基准跑到半根 K 线上
DEFAULT_END = "20261202"
START = "20200101"

DDL = """
CREATE TABLE IF NOT EXISTS {table} (
    is_limit_up BOOLEAN, is_limit_down BOOLEAN, provider VARCHAR(32),
    code VARCHAR(32), name VARCHAR(32), level VARCHAR(32),
    open FLOAT, close FLOAT, high FLOAT, low FLOAT,
    volume FLOAT, turnover FLOAT, change_pct FLOAT, turnover_rate FLOAT,
    id VARCHAR NOT NULL, entity_id VARCHAR, timestamp DATETIME,
    PRIMARY KEY (id)
)
"""


def log(msg):
    """进度一律走 stderr，stdout 留给被丢弃的库噪音。"""
    print(msg, file=sys.stderr, flush=True)


def ensure_schema(path, table):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    # WAL：并发写时锁持有时间更短，16 线程写入时能显著减少 "database is locked"
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute(DDL.format(table=table))
    conn.execute(f"CREATE INDEX IF NOT EXISTS {table}_entity_id_index ON {table} (entity_id)")
    conn.execute(f"CREATE INDEX IF NOT EXISTS {table}_timestamp_index ON {table} (timestamp)")
    conn.commit()
    conn.close()


def load_stocks(limit=None):
    """从 meta 取股票池，避免和 full_sync 的过滤逻辑产生第二套真相。"""
    conn = sqlite3.connect(f"file:{META_DB}?mode=ro", uri=True)
    rows = conn.execute(
        """SELECT code, entity_id FROM stock
           WHERE exchange IN ('sh','sz')
           AND (code >= '600000' OR code >= '000000' AND code < '003000'
                OR code >= '300000' AND code < '302000')
           AND code < '688000'
           AND (name IS NULL OR name NOT LIKE '%ST%')
           ORDER BY code"""
    ).fetchall()
    conn.close()
    if limit:
        rows = rows[:limit]
    return rows


def _fetch(symbol, end, adjust, retries=2):
    last = None
    for attempt in range(retries + 1):
        try:
            df = ak.stock_zh_a_daily(
                symbol=symbol, start_date=START, end_date=end, adjust=adjust
            )
            return df if df is not None and len(df) else None
        except Exception as exc:  # 网络抖动/限流
            last = exc
            time.sleep(0.6 * (attempt + 1))
    raise RuntimeError(str(last))


def _rows(df, eid, code, provider="em"):
    """把 akshare 的 df 转成两张表共用的记录；change_pct 按各自序列算。"""
    if df is None or len(df) == 0:
        raise ValueError("akshare 返回空表")
    if "date" not in df.columns:
        raise ValueError("akshare 返回缺 date 列：%s" % list(df.columns)[:6])
    out = []
    prev_close = None
    for _, r in df.iterrows():
        day = pd.Timestamp(r["date"]).strftime("%Y-%m-%d")
        close = float(r["close"])
        chg = 0.0 if not prev_close else (close / prev_close - 1) * 100
        turnover = float(r["amount"]) if "amount" in r and pd.notna(r["amount"]) else 0.0
        out.append((
            eid + "_" + day.replace("-", ""), eid, code, "", "1d", provider,
            float(r["open"]), close, float(r["high"]), float(r["low"]),
            float(r["volume"]), turnover, round(chg, 4), 0.0,
            False, False, day + " 00:00:00",
        ))
        prev_close = close
    return out


def _write(path, table, rows, retries=6):
    last = None
    for attempt in range(retries):
        try:
            return _write_once(path, table, rows)
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower():
                raise
            last = exc
            time.sleep(0.4 * (attempt + 1))   # 0.4s / 0.8s / 1.2s …
    raise RuntimeError("写库持续锁冲突：%s" % last)


def _write_once(path, table, rows):
    conn = sqlite3.connect(path, timeout=60)
    conn.executemany(
        f"""INSERT OR REPLACE INTO {table}
            (id, entity_id, code, name, level, provider,
             open, close, high, low, volume, turnover,
             change_pct, turnover_rate, is_limit_up, is_limit_down, timestamp)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        rows,
    )
    conn.commit()
    conn.close()


def _done(path, table, eid, end_iso):
    conn = sqlite3.connect(path, timeout=30)
    try:
        return conn.execute(
            f"SELECT 1 FROM {table} WHERE entity_id=? AND timestamp LIKE ? LIMIT 1",
            (eid, end_iso + "%"),
        ).fetchone() is not None
    finally:
        conn.close()


def sync_one(args):
    code, eid, end = args
    # entity_id 形如 stock_sh_600519 → akshare 需要 sh600519
    symbol = eid.split("_", 1)[1].replace("_", "")
    end_iso = "%s-%s-%s" % (end[:4], end[4:6], end[6:])

    # 断点续传：两张表都已经到目标日才跳过，避免 raw 缺一半却被误判为完成
    if _done(HFQ_NEW, "stock_1d_hfq_kdata", eid, end_iso) and _done(
        RAW_NEW, "stock_1d_kdata", eid, end_iso
    ):
        return (code, 0, 0, "skip")

    try:
        df_h = _fetch(symbol, end, "hfq")
        rows_h = _rows(df_h, eid, code)
        _write(HFQ_NEW, "stock_1d_hfq_kdata", rows_h)
    except Exception as exc:
        return (code, 0, 0, "hfq失败:%s" % str(exc)[:60])

    try:
        df_r = _fetch(symbol, end, "")
        rows_r = _rows(df_r, eid, code)
        _write(RAW_NEW, "stock_1d_kdata", rows_r)
    except Exception as exc:
        # hfq 成功但 raw 失败也算部分失败，必须报出来
        return (code, len(rows_h), 0, "raw失败:%s" % str(exc)[:60])

    return (code, len(rows_h), len(rows_r), "ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 只，用于试跑")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--end", default=DEFAULT_END, help="结束日 YYYYMMDD（默认最后一个已收盘交易日）")
    args = ap.parse_args()

    ensure_schema(HFQ_NEW, "stock_1d_hfq_kdata")
    ensure_schema(RAW_NEW, "stock_1d_kdata")

    stocks = load_stocks(args.limit or None)
    log("=" * 60)
    log("[重建日线库] %s | 股票 %d 只 | 区间 %s~%s | 并发 %d"
        % (datetime.now().strftime("%F %T"), len(stocks), START, args.end, args.workers))
    log("  输出: %s + %s" % (os.path.basename(HFQ_NEW), os.path.basename(RAW_NEW)))
    log("=" * 60)

    tasks = [(code, eid, args.end) for code, eid in stocks]
    ok = 0
    partial = 0
    skipped = 0
    failed = []
    total_h = total_r = 0
    t0 = time.time()

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futures = {ex.submit(sync_one, t): t for t in tasks}
        for i, fut in enumerate(as_completed(futures)):
            code, nh, nr, status = fut.result()
            if status == "skip":
                skipped += 1
            elif status == "ok":
                ok += 1
                total_h += nh
                total_r += nr
            elif nh > 0:
                partial += 1
                total_h += nh
                failed.append((code, status))
            else:
                failed.append((code, status))

            done = i + 1
            if done % 100 == 0 or done == len(tasks):
                el = time.time() - t0
                rate = done / el if el else 0
                eta = (len(tasks) - done) / rate if rate else 0
                log("  进度 %d/%d | 成功 %d | 跳过 %d | 部分 %d | 失败 %d | %.1f只/秒 | 剩余 %.0fs"
                    % (done, len(tasks), ok, skipped, partial, len(failed), rate, eta))

    log("\n[完成] 耗时 %.1f 分钟" % ((time.time() - t0) / 60))
    log("  成功 %d 只 | 部分 %d 只 | 失败 %d 只" % (ok, partial, len(failed)))
    log("  hfq 写入 %d 行 | raw 写入 %d 行" % (total_h, total_r))
    if failed:
        log("  失败样本（前 10）: %s" % failed[:10])

    # 落一份状态文件，供页面/巡检读取
    try:
        status_dir = os.path.expanduser("~/zvt-home/logs/status")
        os.makedirs(status_dir, exist_ok=True)
        with open(os.path.join(status_dir, "sync_hfq.txt"), "w", encoding="utf-8") as f:
            f.write("END %s | ok=%d partial=%d failed=%d | hfq_rows=%d raw_rows=%d\n"
                    % (args.end, ok, partial, len(failed), total_h, total_r))
    except Exception as exc:
        log("  ⚠️ 状态文件写入失败: %s" % exc)

    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
