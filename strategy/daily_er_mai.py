#!/usr/bin/env python3
"""
日线二买量化增强策略 v1

实际执行 5 步（原注释写的"7步"与实现不符，2026-12-02 更正）：
  0. 股票池：沪深主板 + 创业板（排除科创/北交/ST）
  1. 缠论二买结构初选（池A）  —— zvt 底分型 + 笔顶/一买底结构 + 不破前低 + 不追高
  2. 短期涨幅过滤（池B）      —— 近 3 交易日涨幅 < 10%
  3. 趋势与均线过滤（池C）    —— close > MA20、MA5 > MA10（周线顶分型为可选开关）
  4. 波动率与强势基因（池D）  —— 近 10 日振幅达标 + 60 日内 MACD 多头连续 ≥5 天
  5. 力度排序（池E）          —— 按 fenxing_power 降序

未实现：基本面筛选（数据源缺）、放量确认（无对应实现）
"""
import os, sys, warnings, time, sqlite3
from datetime import datetime, timedelta
import pandas as pd
import numpy as np
import requests, json
warnings.filterwarnings('ignore')
sys.path.insert(0, "/home/ubuntu/.hermes/hermes-agent")

# ---------- Feishu Config ----------
# 凭据不再硬编码：优先读环境变量，其次读 ~/zvt-home/.env（权限 600）。
# 避免脚本被复制/备份/误提交时泄露 App Secret。
def _load_env_file(path="~/zvt-home/.env"):
    """极简 .env 读取：KEY=VALUE，忽略注释与空行；已存在的环境变量优先。"""
    try:
        p = os.path.expanduser(path)
        if not os.path.isfile(p):
            return
        with open(p, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip().strip('"').strip("'")
                if k and k not in os.environ:
                    os.environ[k] = v
    except Exception:
        pass


_load_env_file()

FEISHU_DOC_ID = os.environ.get("FEISHU_DOC_ID", "LqNpdsJQwo7OZ4x5yaicKHwznbc")
FEISHU_APP_ID = os.environ.get("FEISHU_APP_ID", "cli_aac502f430f8dbe3")
FEISHU_APP_SECRET = os.environ.get("FEISHU_APP_SECRET", "")

# ---------- Config ----------
TRADE_DATE = os.environ.get("TRADE_DATE", (datetime.now()).strftime("%Y-%m-%d"))  # 支持补跑: TRADE_DATE=2026-08-07
START_DATE = "2025-01-01"
END_DATE = os.environ.get("END_DATE", TRADE_DATE)
DB_PATH = os.path.expanduser("~/zvt-home/trade_signals.db")
SIGNAL_TYPE = "日线二买"

# ---------- 策略开关（均可用环境变量覆盖） ----------
# 底分型新鲜度窗口（交易日）。原按自然日 7 天，跨周末实际只剩 3-4 个交易日；
# 7 个自然日 ≈ 5 个交易日，改用交易日后行为基本等价且不再受周末影响。
FRESH_TRADE_DAYS = int(os.environ.get("FRESH_TRADE_DAYS", "5"))
# 周线顶分型过滤：默认关闭。开启会改变现有信号输出，建议先回测再开。
WEEKLY_TOP_FILTER = os.environ.get("WEEKLY_TOP_FILTER", "0") == "1"
# 振幅过滤：候选样本不足 AMP_MIN_SAMPLE 时改用固定下限（%），
# 避免小样本中位数把候选随机砍掉一半。
AMP_MIN_SAMPLE = int(os.environ.get("AMP_MIN_SAMPLE", "20"))
AMP_FLOOR_PCT = float(os.environ.get("AMP_FLOOR_PCT", "4.0"))
# 连续出现判定：与上次信号相隔多少个交易日以内仍视为同一次连续（原按自然日 3 天）
STREAK_MAX_GAP_TRADE_DAYS = int(os.environ.get("STREAK_MAX_GAP_TRADE_DAYS", "2"))

# ---------- 量能确认（步骤2b，2026-12-03 新增） ----------
# 缠论二买的核心量能特征：回调缩量、企稳放量。
#   shrink = 分型日之前 5 根均量 ÷ 再往前 20 根均量   ≤ VOL_SHRINK_RATIO   （回调缩量）
#   expand = 最新交易日量   ÷ 其前 5 根均量           ≥ VOL_EXPAND_RATIO   （企稳放量）
# 数据不足时不误杀，标记为 insufficient 并放行。
# 默认关闭：阈值尚未用历史数据标定，直接开启会淘汰约 98% 的候选
# （实测 2026-12-02：42 只候选仅 1 只同时满足两条）。标定后再置 VOL_CONFIRM=1。
VOL_CONFIRM = os.environ.get("VOL_CONFIRM", "0") == "1"
VOL_SHRINK_RATIO = float(os.environ.get("VOL_SHRINK_RATIO", "0.85"))
VOL_EXPAND_RATIO = float(os.environ.get("VOL_EXPAND_RATIO", "1.2"))
VOL_LOOKBACK = int(os.environ.get("VOL_LOOKBACK", "5"))
VOL_BASE = int(os.environ.get("VOL_BASE", "20"))
# ---------- 力度门槛（步骤 4.5，2026-12-04 新增） ----------
# 池D 之后、排序之前，只保留 fenxing_power >= MIN_STRENGTH 的候选。
# 0 = 关闭，保持原有行为（用户口径：新增过滤一律默认不改变现有输出）。
# 两年回放（404 交易日 / 2007 笔，2025-04 ~ 2026-12）参考数据：
#   持有 10 天：强档(>=0.10) +0.99%/笔、盈亏比 1.97、回撤 -14.8%；
#               0.05~0.10 +0.51%；<0.05 +0.24%
#   持有 5 天： 强档 +0.60% / 中档 +0.52% / 弱档 +0.18%
# 注意：整体仍落在随机选股的分布区间内，尚未达到统计显著，故只做开关不做默认。
MIN_STRENGTH = float(os.environ.get("MIN_STRENGTH", "0.0"))

# ---------- 因子读取模式（补数专用，2026-12-05 新增） ----------
# ZEN_ONLY_COMPUTE=1 时 step1 用 only_compute_factor=True：直接读因子库里已算好的分型，
# 不再从 K 线重算。全市场扫描从 ~40 分钟降到分钟级，适合批量补历史日期。
# 前提是因子库覆盖目标日期（有覆盖率守卫兜底）。默认 0 = 原行为（重算）。
ZEN_ONLY_COMPUTE = os.environ.get("ZEN_ONLY_COMPUTE", "0") == "1"
# FAST_POOL_A=1：池A 直接读因子库已算好的分型（不重算），补历史日期专用。
# 实测整轮从 ~40 分钟降到十几秒。前提是因子库覆盖目标日期。
FAST_POOL_A = os.environ.get("FAST_POOL_A", "0") == "1"

# 信号来源显示标签：zvt=步骤1 S1(v2逻辑)，self_bottom=步骤1 S2(v3自算底分型)
SIGNAL_LABEL = {"zvt": "V2", "self_bottom": "V3"}
def sig_label(item):
    return SIGNAL_LABEL.get(item.get('signal_source'), item.get('signal_source') or '?')

def rescale_to_raw(pool, trade_date):
    """把 hfq 绝对价换算成真实成交价（close / ma5 / ma20）。

    因子在 hfq 序列上算（连续、不随除权漂移），但**展示与下单必须用真实价**。
    同一根 bar 上 hfq 与 raw 只差一个常数因子：factor = raw_close / hfq_close，
    所以乘一下就能把任何 hfq 价换成当天的真实价。百分数字段不受影响。
    """
    if not pool:
        return pool
    raw_db = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_kdata.db")
    if not os.path.isfile(raw_db):
        print("  ⚠️ 不复权库不存在，价格保持 hfq 口径: %s" % raw_db)
        return pool
    conn = sqlite3.connect("file:%s?mode=ro" % raw_db, uri=True)
    fixed = 0
    try:
        for item in pool:
            hfq_close = item.get('close')
            if not hfq_close:
                continue
            row = conn.execute(
                "SELECT close FROM stock_1d_kdata WHERE entity_id=? AND substr(timestamp,1,10)=?",
                (item['entity_id'], trade_date),
            ).fetchone()
            if not row or not row[0]:
                continue
            factor = float(row[0]) / float(hfq_close)
            if abs(factor - 1.0) < 1e-9:
                continue
            item['close'] = round(float(hfq_close) * factor, 2)
            for k in ('ma5', 'ma20'):
                if item.get(k):
                    item[k] = round(float(item[k]) * factor, 2)
            fixed += 1
    finally:
        conn.close()
    print("\n[价格口径] %d/%d 只的 close/ma5/ma20 已从 hfq 换算为真实成交价" % (fixed, len(pool)))
    return pool


STATUS_FILE = "/tmp/er_mai_status.txt"

# ---------- 因子层防退化（2026-12-03 新增） ----------
# zvt 会把「进行中的笔」那根 K 线的 NULL 分型写进库；下次见到该行已存在就判
# "no need to compute"，NULL 被永久固化，越积越多 → 池A 凭空变少。
# 对策：每天开跑前删掉最近 N 个交易日的因子行，强制重算。
#   ZEN_REFRESH_DAYS=0 关闭；ZEN_REFRESH_DRY=1 只统计不删除。
# ⚠️ 2026-12-04 起默认关闭：尾删 N 天后让 zvt 从锚点补算，结果与全窗口重算不一致
#    （实测同一只票同一交易日，尾删重算得 up、干净重算得 down；11-26 的正分型数
#     全量重建为 3339、尾删重算后只剩 884）。这种不一致会一路传染给后续所有交易日。
#     NULL 尾巴改用「定期全量重建 + 覆盖率守卫」处理，不要再靠尾删。
ZEN_REFRESH_DAYS = int(os.environ.get("ZEN_REFRESH_DAYS", "0"))
ZEN_REFRESH_DRY = os.environ.get("ZEN_REFRESH_DRY", "0") == "1"
ZEN_DB = os.path.expanduser("~/zvt-home/data/zvt/zvt_stock_1d_zen_factor.db")

# ---------- 每日运行快照 ----------
# 供 quant-agent-lab「数据健康」页读取：每天池 A→E 各剩多少、运行成功与否。
# 写 JSON 文件而不是跨库写应用数据库——策略脚本不该去碰别的进程的 sqlite。
SNAPSHOT_DIR = os.path.expanduser("~/zvt-home/logs/daily")
RUN_STATE = {"pools": {}, "doc_url": "", "strength": {}}


def _write_snapshot(status_text):
    """把当前运行状态落一份结构化快照（幂等，同一天重跑会覆盖）。"""
    try:
        os.makedirs(SNAPSHOT_DIR, exist_ok=True)
        payload = {
            "trade_date": TRADE_DATE,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            # 成功的运行会把文档 URL 当状态写出去，快照里归一成 ok
            "status": "ok" if (status_text or "").startswith("http")
                      else ((status_text or "").split("|")[0].strip() or "UNKNOWN"),
            "status_raw": status_text or "",
            "pools": dict(RUN_STATE["pools"]),
            "strength_filter": dict(RUN_STATE.get("strength") or {}),
            "doc_url": RUN_STATE.get("doc_url") or "",
        }
        path = os.path.join(SNAPSHOT_DIR, "%s.json" % TRADE_DATE)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=1)
    except Exception as e:
        # 快照失败不影响主流程，但必须可见
        print("  ⚠️ 运行快照写入失败: %s" % e)


def write_status(msg):
    """将运行状态写入固定文件供 cron 读取（stdout 已重定向 /dev/null）"""
    try:
        with open(STATUS_FILE, "w") as f:
            f.write(msg)
    except Exception:
        pass
    _write_snapshot(msg)

def get_entity_ids():
    """从EM meta获取所有主板+创业板股票 entity_id"""
    import sqlite3
    meta_db = os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db")
    conn = sqlite3.connect(meta_db)
    rows = conn.execute("""
        SELECT code, name, entity_id FROM stock 
        WHERE exchange IN ('sh','sz')
        AND (code >= '600000' OR code >= '000000' AND code < '003000' 
             OR code >= '300000' AND code < '302000')
        AND code < '688000'                          -- 显式排除科创板(688/689)，勿依赖数据源恰好为空
        AND (name IS NULL OR name NOT LIKE '%ST%')   -- 排除 ST/*ST
        ORDER BY code
    """).fetchall()
    conn.close()
    return rows  # [(code, name, entity_id), ...]


def refresh_recent_zen_factors(days=None, dry=None):
    """删除最近 N 个交易日的因子行，强制 zvt 重算。

    背景：zvt 把「进行中的笔」那根 K 线的 NULL 分型持久化后，下次判定
    "no need to compute" 永久跳过，NULL 逐日累积，池A 会凭空变少——
    而报告只会显示「今日无信号」，与真实的无机会无法区分。

    只删尾部 N 天：zvt 从每只股票最后一条记录往后补算，删几天就重算几天。
    返回 (影响行数, 起始交易日)。
    """
    if days is None:
        days = ZEN_REFRESH_DAYS
    if dry is None:
        dry = ZEN_REFRESH_DRY
    if days <= 0:
        print("\n[因子刷新] 已关闭（ZEN_REFRESH_DAYS=0）")
        return 0, None
    if not os.path.isfile(ZEN_DB):
        print("\n[因子刷新] ⚠️ 因子库不存在，跳过: %s" % ZEN_DB)
        return 0, None

    conn = sqlite3.connect(ZEN_DB)
    try:
        dates = [r[0] for r in conn.execute(
            "SELECT DISTINCT substr(timestamp,1,10) AS d FROM stock_1d_zen_factor "
            "ORDER BY d DESC LIMIT ?", (days,)).fetchall()]
        if not dates:
            print("\n[因子刷新] 库内无数据，跳过")
            return 0, None
        start, end = min(dates), max(dates)
        n = conn.execute(
            "SELECT COUNT(*) FROM stock_1d_zen_factor WHERE substr(timestamp,1,10) >= ?",
            (start,)).fetchone()[0]
        print("\n[因子刷新] 最近 %d 个交易日（%s ~ %s）共 %d 行" % (len(dates), start, end, n))
        if dry:
            print("  🧪 DRY-RUN：未删除")
            return n, start
        cur = conn.execute(
            "DELETE FROM stock_1d_zen_factor WHERE substr(timestamp,1,10) >= ?", (start,))
        conn.commit()
        print("  ✅ 已删除 %d 行，本次扫描将强制重算" % cur.rowcount)
        return cur.rowcount, start
    finally:
        conn.close()

def _s2_self_bottom(eid, s):
    """S2 自算底分型二买检测（v3）⚠️ 已停用 2026-08-24：宁缺毋滥，不再兜底捕捉。
    保留代码便于恢复。原说明（背景：zvt 的 tmp_di/bi_di/fenxing_power 在"进行中的笔"上不输出（金利华电
    7/31 后分型列全 None），导致回调底分型晚报 3-5 天甚至漏报。
    本函数不依赖 zvt 分型列，用 K线 high/low 自算标准底分型：
      1) 最近底分型（中间K线 low 严格最低），信号距今 ≤3 交易日
      2) 破位作废：最新收盘 < 信号日低点 → 分型已被破坏
      3) 上涨段证明：信号日前 60 日内最低点之后到信号日前涨幅 ≥15%
      4) 不破前低：信号日 low ≥ 60日最低×0.97（类二买，一买参考用60日最低）
      5) 入场距离：最新收盘/信号日low-1 ≤ 10%
    返回 dict 或 None。
    """
    n = len(s)
    highs = s['high'].values
    lows = s['low'].values
    closes = s['close'].values
    # 1) 自算标准底分型
    bottoms = [i for i in range(1, n - 1) if lows[i] < lows[i-1] and lows[i] < lows[i+1]]
    if not bottoms:
        return None
    sig_i = bottoms[-1]
    sig_low = lows[sig_i]
    # 新鲜度 ≤3 交易日
    gap = n - 1 - sig_i
    if gap > 3:
        return None
    # 2) 破位作废
    if closes[-1] < sig_low:
        return None
    # 3) 上涨段证明：60日窗口最低点之后到信号日前涨幅 ≥15%
    w0 = max(0, sig_i - 60)
    win_lows = lows[w0:sig_i]
    win_highs = highs[w0:sig_i]
    if len(win_lows) == 0:
        return None
    min_pos = int(np.argmin(win_lows))
    buy1_low = win_lows[min_pos]
    max_high = win_highs[min_pos:].max() if min_pos < len(win_highs) else 0
    rally = max_high / buy1_low - 1 if buy1_low > 0 else 0
    if rally < 0.15:
        return None
    # 4) 不破前低（一买参考=60日最低）
    if sig_low < buy1_low * 0.97:
        return None
    # 4.5) 回调笔成形（2026-08-19 v3收紧）：信号日前20根内最高点到信号日 ≥4 根K线
    #      ——日线级别过滤：<4根=次级别回调（上涨笔内部波动），不构成日线笔，不是日线二买
    w20 = max(0, sig_i - 20)
    seg_hi = highs[w20:sig_i]
    if len(seg_hi) < 4:
        return None
    hi_pos = w20 + int(np.argmax(seg_hi))
    if sig_i - hi_pos < 4:
        return None
    # 4.6) 回调结束确认（v3收紧）：最新收盘 > MA5 —— 排除下跌中继（81%误报收盘在MA5下方）
    if n >= 5:
        ma5_val = closes[-5:].mean()
        if closes[-1] <= ma5_val:
            return None
    # 5) 入场距离 ≤10%
    latest_close = closes[-1]
    if latest_close / sig_low - 1 > 0.10:
        return None
    # 6) 自算力度：(前一根K线 high - 信号日 low)/信号日 low
    prev_high = highs[sig_i - 1] if sig_i > 0 else max_high
    strength = (prev_high - sig_low) / sig_low if sig_low > 0 else 0
    if strength <= 0:
        return None
    return {
        'entity_id': eid,
        'strength': float(strength),
        'close': float(latest_close),
        'signal_source': 'self_bottom',
    }

def _s1_zvt_bottom(eid, s, has_low):
    """S1 zvt 底分型信号（v2 逻辑原样，2026-08-11 即时信号源）
    信号=fenxing_power>0 底分型；前置结构：笔顶 bi_ding + 一买 bi_di + 不破前低。"""
    fx_mask = s['fenxing_power'].fillna(0) > 0
    if not fx_mask.any():
        return None
    fx_dates = s[fx_mask].index
    latest_fx_date = fx_dates[-1]
    latest_close = s['close'].iloc[-1]

    # 新鲜度：底分型距今 ≤ FRESH_TRADE_DAYS 个交易日
    # 原实现按自然日 7 天，跨周末会被吃掉 2 天，实际只剩 3-4 个交易日；
    # 改为按 K 线根数计算，行为稳定且不受周末/节假日影响。
    try:
        bars_after = len(s.loc[latest_fx_date:]) - 1
    except Exception:
        bars_after = (s.index[-1] - latest_fx_date).days  # 兜底：退回自然日
    if bars_after > FRESH_TRADE_DAYS:
        return None

    # 方向检查：底分型须在回调笔中（排除一买底/上升起点）
    direction = s.loc[latest_fx_date].get('current_direction')
    if direction != 'down':
        return None

    # 底分型之前找最近的笔顶（上升笔终点）
    before_fx = s.loc[:latest_fx_date]
    ding_mask = before_fx['bi_ding'].notna() & (before_fx['bi_ding'] > 0)
    if not ding_mask.any():
        return None
    ding_dates = before_fx[ding_mask].index
    latest_ding_date = ding_dates[-1]

    # 笔顶之前找最近的一买底
    before_ding = s.loc[:latest_ding_date]
    prev_di_mask = before_ding['bi_di'].notna() & (before_ding['bi_di'] > 0)
    if not prev_di_mask.any():
        return None
    prev_di_dates = before_ding[prev_di_mask].index
    prev_di_date = prev_di_dates[-1]

    # 一买底距底分型 ≤90天（同一轮上涨）
    if (latest_fx_date - prev_di_date).days > 90:
        return None

    # 破位检查：当前底不破一买低点（允许3%浮动=类二买）
    if has_low:
        current_low = s.loc[latest_fx_date, 'low']
        prev_low = s.loc[prev_di_date, 'low']
    else:
        current_low = s.loc[latest_fx_date, 'close']
        prev_low = s.loc[prev_di_date, 'close']

    if current_low < prev_low * 0.97:
        return None

    # 分型力度验证
    strength = s.loc[latest_fx_date].get('fenxing_power', 0)
    if not strength or pd.isna(strength) or float(strength) <= 0:
        return None

    # 入场距离过滤：现价距二买点低点 ≤10%
    if current_low > 0 and (latest_close / current_low - 1) > 0.10:
        return None

    return {
        'entity_id': eid,
        'strength': float(strength),
        'close': latest_close,
        'signal_source': 'zvt',
        'signal_date': str(latest_fx_date)[:10],   # 供步骤2b量能确认定位分型日
    }

def check_factor_coverage(target_date, expected, min_ratio=0.8, max_gap_days=10):
    """因子库覆盖率守卫（检查**锚点日**，不是目标日）。

    事故背景（2026-12-04）：并发读锁导致 zvt 写库失败，11-27~12-03 只剩 649/4385 只，
    而管线照常跑完并报「今日无信号」——数据缺失被伪装成市场没机会。

    注意：目标日（END_DATE）的因子行本来就是本次扫描才算出来的，
    直接查目标日会 100% 误报。正确的判据是「库里 <= 目标日的最近一个交易日」：
      * 覆盖不足 → 历史被截断，后续都是错链，必须拦
      * 与目标日间隔过大 → 库停更，同样拦

    返回 (实际行数, 覆盖率, 锚点日)。
    """
    import sqlite3 as _sq
    conn = _sq.connect("file:%s?mode=ro" % ZEN_DB, uri=True)
    try:
        anchor = conn.execute(
            "SELECT MAX(substr(timestamp,1,10)) FROM stock_1d_zen_factor WHERE substr(timestamp,1,10) <= ?",
            (target_date,),
        ).fetchone()[0]
        if not anchor:
            raise RuntimeError("因子库为空")
        n = conn.execute(
            "SELECT COUNT(DISTINCT entity_id) FROM stock_1d_zen_factor WHERE substr(timestamp,1,10)=?",
            (anchor,),
        ).fetchone()[0]
        span = conn.execute(
            "SELECT COUNT(DISTINCT substr(timestamp,1,10)) FROM stock_1d_zen_factor "
            "WHERE substr(timestamp,1,10) > ? AND substr(timestamp,1,10) <= ?",
            (anchor, target_date),
        ).fetchone()[0]
    finally:
        conn.close()
    if span > max_gap_days:
        raise RuntimeError(
            "因子库停更：锚点日 %s 距目标日 %s 有 %d 个交易日（>%d），请先补因子"
            % (anchor, target_date, span, max_gap_days)
        )
    ratio = (n / expected) if expected else 0.0
    if ratio < min_ratio:
        raise RuntimeError(
            "因子库覆盖率不足：锚点日 %s 只有 %d/%d 只（%.0f%% < %.0f%%），"
            "很可能是写库失败或刷新中断，本次结果不可信"
            % (anchor, n, expected, ratio * 100, min_ratio * 100)
        )
    return n, ratio, anchor


def _fast_pool_a(entities, trade_date):
    """从因子库直接读分型，复刻 _s1_zvt_bottom 的判定（不调用 zvt 重算）。

    必须加载**全历史**（START_DATE 起）：_s1_zvt_bottom 依赖 zvt 的笔结构，
    历史长度不同会导致 bi_di/bi_ding 不同，结果对不上。实测只取 200 天会多出 36 只。
    """
    import pandas as pd

    eids = set(e[2] for e in entities)
    conn = sqlite3.connect("file:%s?mode=ro" % ZEN_DB, uri=True)
    try:
        rows = pd.read_sql_query(
            "SELECT entity_id, substr(timestamp,1,10) AS d, close, low, fenxing_power, "
            "current_direction, bi_di, bi_ding FROM stock_1d_zen_factor "
            "WHERE substr(timestamp,1,10) <= ? AND substr(timestamp,1,10) >= ? "
            "ORDER BY entity_id, timestamp",
            conn, params=(trade_date, START_DATE))
    finally:
        conn.close()

    pool_a = []
    for eid, g in rows.groupby("entity_id", sort=False):
        if eid not in eids or len(g) < 60:
            continue
        s = g.set_index(pd.to_datetime(g["d"]))[
            ["close", "low", "fenxing_power", "current_direction", "bi_di", "bi_ding"]]
        hit = _s1_zvt_bottom(eid, s, True)
        if hit is not None:
            pool_a.append(hit)
    return pool_a


def step1_zen_bottom(entities, max_stocks=None):
    """
    步骤1 v2 (2026-08-11): 二买结构初选 — 底分型即时信号源

    返回 (pool_a, diag)；diag['status'] = ok / partial_failed / compute_failed / no_candidates。
    原实现 max_stocks=4000 会在代码升序上静默截断股票池（全市场已 4386 只，
    603xxx/605xxx 共 386 只从未被扫描），2026-12-02 改为默认不截断并显式告警。
    
    原版用 bi_di（笔底确认）做信号，但 zvt 笔确认滞后 4-5 个交易日，
    导致信号报出时已远离入场点（603379 案例：7/28 底分型 8/10 才报，已涨17%）。
    
    v2 改用 fenxing_power>0 的底分型（收盘当天即可见）做信号日：
      a) 最近底分型距今天数 ≤ 7（新鲜度窗口，原15）
      b) 底分型日 current_direction=='down'（回调中，排除一买底/上升起点）
      c) 底分型之前存在笔顶(bi_ding)，更早存在一买底(bi_di)
      d) 一买底距底分型 ≤ 90 天（同一轮上涨）
      e) 底分型低点 ≥ 一买低点×0.97（不破前低，类二买）
      f) 分型力度 fenxing_power > 0
      g) 入场距离：最新收盘/底分型低点-1 ≤ 10%（防追高）
    """
    print("\n[步骤1] 缠论二买结构初选v2（底分型即时信号源）...")
    if FAST_POOL_A:
        pool_a = _fast_pool_a(entities, TRADE_DATE)
        print("  ✅ 池A: %d 只（FAST_POOL_A 直接读因子库，未重算）" % len(pool_a))
        return pool_a, {'status': 'ok' if pool_a else 'no_candidates', 'error': None,
                        'batches_total': 1, 'batches_failed': 0}

    from zvt.factors.zen.zen_factor import TrendingFactor
    
    pool_a = []
    batch_size = 50
    # 2026-12-02：max_stocks 原默认 4000，而全市场已 4386 只。按代码升序截断
    # 会整段漏掉 603xxx/605xxx（386 只）。改为默认不截断，若显式设置则告警。
    if max_stocks and len(entities) > max_stocks:
        print("  ⚠️ 股票池被截断: %d/%d（max_stocks=%d），部分标的不会被扫描"
              % (max_stocks, len(entities), max_stocks))
    eids = [e[2] for e in (entities[:max_stocks] if max_stocks else entities)]
    import io, contextlib

    batches_total = 0
    batches_failed = 0
    last_error = None

    for i in range(0, len(eids), batch_size):
        batches_total += 1
        batch = eids[i:i+batch_size]
        try:
            f = TrendingFactor(
                entity_ids=batch, start_timestamp=START_DATE, end_timestamp=END_DATE,
                provider='em', need_persist=True, only_load_factor=False,
                only_compute_factor=ZEN_ONLY_COMPUTE)
            with contextlib.redirect_stdout(io.StringIO()):  # 抑制zvt海量print
                f.compute()
            
            if f.factor_df is not None and len(f.factor_df) > 0:
                df = f.factor_df.copy()
                has_low = 'low' in df.columns
                
                for eid in df.index.get_level_values(0).unique():
                    s = df.xs(eid, level='entity_id')
                    if len(s) < 60:
                        continue

                    # S1: zvt 底分型信号（v2 逻辑）
                    # S2 自算底分型兜底（v3）已停用 2026-08-24：宁缺毋滥，不是所有机会都要抓住。
                    # 恢复时取消下面两行注释即可。
                    hit = _s1_zvt_bottom(eid, s, has_low)
                    # if hit is None:
                    #     hit = _s2_self_bottom(eid, s)
                    if hit is not None:
                        pool_a.append(hit)
        except Exception as e:
            batches_failed += 1
            last_error = "%s: %s" % (type(e).__name__, e)
            print("  ⚠️ 批次 %d 计算失败 [%s..%s]: %s"
                  % (batches_total, batch[0], batch[-1], last_error))

        if (i//batch_size + 1) % 2 == 0:
            print("  → %d 只已扫描, 池A: %d" % (min(i+batch_size, len(eids)), len(pool_a)))
    
    print("  ✅ 池A: %d 只（二买结构通过）" % len(pool_a))
    if pool_a:
        v3_n = sum(1 for x in pool_a if x.get('signal_source') == 'self_bottom')
        if v3_n:
            print("  📌 其中 V3自算底分型捕捉: %d 只（其余为 V2 zvt 底分型）" % v3_n)
        for x in pool_a:
            code = eid_to_code(x['entity_id'])
            print("    %s 来源=%s 力度=%.4f 收盘=%.2f" % (code, sig_label(x), x['strength'], x['close']))

    if batches_total == 0:
        status = 'no_candidates'
    elif batches_failed == 0:
        status = 'ok'
    elif batches_failed < batches_total:
        status = 'partial_failed'
    else:
        status = 'compute_failed'

    diag = {'status': status, 'error': last_error,
            'batches_total': batches_total, 'batches_failed': batches_failed}
    if batches_failed:
        print("  ⚠️ 步骤1 失败批次 %d/%d | 状态=%s" % (batches_failed, batches_total, status))
    return pool_a, diag

def eid_to_code(eid):
    """Convert entity_id to stock code"""
    if eid.startswith("stock_sh_"):
        return eid.replace("stock_sh_", "")
    elif eid.startswith("stock_sz_"):
        return eid.replace("stock_sz_", "")
    return eid

def print_pool_detail(label, pool, fields=None):
    """当池A<10时，详细列出每个池的候选"""
    if not pool:
        print("    （空）")
        return
    for item in pool:
        code = eid_to_code(item['entity_id'])
        parts = [code]
        if fields:
            for f in fields:
                v = item.get(f)
                if v is not None:
                    parts.append("%s=%.2f" % (f, v) if isinstance(v, (int, float)) else "%s=%s" % (f, v))
        print("    %s" % " | ".join(parts))

def step2_short_term_filter(pool_a, entities_lookup, verbose=False):
    """步骤2: 前3日累计涨幅 < 10%"""
    print("\n[步骤2] 短期涨幅过滤（3日涨幅 < 10%）...")
    import sqlite3
    
    em_db = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")
    conn = sqlite3.connect(em_db)
    
    pool_b = []
    filtered_b = []
    for item in pool_a:
        eid = item['entity_id']
        # Get last 5 trading days close prices
        rows = conn.execute("""
            SELECT close, timestamp FROM stock_1d_hfq_kdata 
            WHERE entity_id = ? AND substr(timestamp,1,10) <= ?
            ORDER BY timestamp DESC LIMIT 5
        """, (eid, TRADE_DATE)).fetchall()
        
        if len(rows) >= 4:
            closes = [r[0] for r in rows]
            pct_3d = (closes[0] - closes[3]) / closes[3]  # 3-day change
            item['pct_3d'] = round(pct_3d * 100, 2)
            if pct_3d < 0.10:  # < 10%
                pool_b.append(item)
            else:
                filtered_b.append(item)
        else:
            # 原实现此处既不进 pool_b 也不进 filtered_b，属于静默丢弃，
            # 导致「淘汰数」统计对不上；显式记录原因。
            filtered_b.append({**item, 'filter_reason': 'K线不足4根(实有%d)' % len(rows)})
    
    conn.close()
    print("  ✅ 池B: %d 只（淘汰 %d 只）" % (len(pool_b), len(pool_a) - len(pool_b)))
    if verbose and filtered_b:
        print("  ❌ 淘汰（3日涨幅≥10%%）:")
        print_pool_detail("淘汰B", filtered_b, ['pct_3d'])
    return pool_b

def step_volume_confirm(pool_b, verbose=False):
    """步骤2b: 量能确认 —— 回调缩量 + 企稳放量

    缠论二买的量能特征：回调段成交萎缩，企稳后放量。
      shrink = 分型日之前 VOL_LOOKBACK 根均量 ÷ 再往前 VOL_BASE 根均量，须 ≤ VOL_SHRINK_RATIO
      expand = 最新交易日成交量 ÷ 其前 VOL_LOOKBACK 根均量，须 ≥ VOL_EXPAND_RATIO

    数据不足（不足 VOL_LOOKBACK+VOL_BASE+1 根）时不误杀，标记 vol_state='insufficient' 并放行。
    返回 (pool_kept, stats)。
    """
    print("\n[步骤2b] 量能确认（回调缩量 ≤%.2f / 企稳放量 ≥%.2f）..."
          % (VOL_SHRINK_RATIO, VOL_EXPAND_RATIO))
    import sqlite3

    em_db = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")
    conn = sqlite3.connect("file:%s?mode=ro" % em_db, uri=True)

    kept, dropped = [], []
    insufficient = 0

    for item in pool_b:
        eid = item['entity_id']
        sd = item.get('signal_date')
        rows = conn.execute("""
            SELECT substr(timestamp,1,10) d, volume
            FROM stock_1d_hfq_kdata WHERE entity_id=?
            ORDER BY timestamp DESC LIMIT 60
        """, (eid,)).fetchall()
        dates = [r[0] for r in rows]
        vols = [float(r[1] or 0) for r in rows]

        if not sd or sd not in dates:
            item['vol_state'] = 'insufficient'
            insufficient += 1
            kept.append(item)
            continue

        si = dates.index(sd)  # 0 = 最新交易日
        if len(vols) < VOL_LOOKBACK + 2 or si + VOL_LOOKBACK + VOL_BASE >= len(vols):
            item['vol_state'] = 'insufficient'
            insufficient += 1
            kept.append(item)
            continue

        # 回调缩量：分型日之前的 LOOKBACK 根 vs 更早的 BASE 根
        recent = vols[si + 1: si + 1 + VOL_LOOKBACK]
        base = vols[si + 1 + VOL_LOOKBACK: si + 1 + VOL_LOOKBACK + VOL_BASE]
        avg_recent = sum(recent) / len(recent) if recent else 0
        avg_base = sum(base) / len(base) if base else 0
        shrink = (avg_recent / avg_base) if avg_base > 0 else None

        # 企稳放量：最新交易日 vs 其前 LOOKBACK 根
        prev = vols[1: 1 + VOL_LOOKBACK]
        avg_prev = sum(prev) / len(prev) if prev else 0
        expand = (vols[0] / avg_prev) if avg_prev > 0 else None

        if shrink is None or expand is None:
            item['vol_state'] = 'insufficient'
            insufficient += 1
            kept.append(item)
            continue

        item['vol_shrink'] = round(shrink, 3)
        item['vol_expand'] = round(expand, 3)

        reasons = []
        if shrink > VOL_SHRINK_RATIO:
            reasons.append("回调未缩量(%.2f>%.2f)" % (shrink, VOL_SHRINK_RATIO))
        if expand < VOL_EXPAND_RATIO:
            reasons.append("企稳未放量(%.2f<%.2f)" % (expand, VOL_EXPAND_RATIO))

        if reasons:
            item['vol_state'] = 'fail'
            item['filter_reason'] = ' + '.join(reasons)
            dropped.append(item)
        else:
            item['vol_state'] = 'ok'
            kept.append(item)

    conn.close()
    stats = {'input': len(pool_b), 'kept': len(kept),
             'eliminated': len(dropped), 'insufficient': insufficient}
    print("  ✅ 池B2: %d 只（淘汰 %d 只，数据不足放行 %d 只）"
          % (len(kept), len(dropped), insufficient))
    if verbose and dropped:
        print("  ❌ 淘汰（量能未通过）:")
        print_pool_detail("淘汰B2", dropped, ['vol_shrink', 'vol_expand', 'filter_reason'])
    return kept, stats


def _weekly_top_fractal(dates, highs, lows):
    """判断最近 3 根周线是否构成顶分型。

    周线由日线按 ISO 年-周聚合：high = max(high)，low = min(low)。
    顶分型成立（中间那根为顶）：
        high[1] > high[0] 且 high[1] > high[2]
        low[1]  > low[0]  且 low[1]  > low[2]
    返回 (是否顶分型, 明细 dict)。
    """
    if not dates or len(dates) < 15:
        return False, {}
    wk = {}
    for d, h, l in zip(dates, highs, lows):
        try:
            iso = d.isocalendar()
            key = (iso[0], iso[1])
        except Exception:
            continue
        if key not in wk:
            wk[key] = [h, l]
        else:
            wk[key][0] = max(wk[key][0], h)
            wk[key][1] = min(wk[key][1], l)
    keys = sorted(wk.keys())
    if len(keys) < 3:
        return False, {}
    k0, k1, k2 = keys[-3], keys[-2], keys[-1]
    h0, l0 = wk[k0]
    h1, l1 = wk[k1]
    h2, l2 = wk[k2]
    is_top = bool(h1 > h0 and h1 > h2 and l1 > l0 and l1 > l2)
    return is_top, {
        'weeks': ["%d-W%02d" % k for k in (k0, k1, k2)],
        'high': [h0, h1, h2],
        'low': [l0, l1, l2],
    }


def step3_trend_ma_filter(pool_b, verbose=False):
    """步骤3: 站上MA20 + MA5>MA10（+ 可选周线顶分型过滤）

    周线顶分型检测由 WEEKLY_TOP_FILTER 开关控制，默认关闭：
    该条件原只写在注释里、代码未实现，直接开启会改变现有信号输出，
    建议先回测确认影响再启用（WEEKLY_TOP_FILTER=1）。
    """
    print("\n[步骤3] 大级别趋势+均线位置过滤...")
    import sqlite3
    
    em_db = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")
    conn = sqlite3.connect(em_db)
    
    pool_c = []
    filtered_c = []
    for item in pool_b:
        eid = item['entity_id']
        close = item['close']
        
        # 取近 260 个交易日（约一年），用于均线与周线判断
        rows = conn.execute("""
            SELECT close, high, low, timestamp FROM stock_1d_hfq_kdata 
            WHERE entity_id = ? AND substr(timestamp,1,10) <= ?
            ORDER BY timestamp DESC LIMIT 260
        """, (eid, TRADE_DATE)).fetchall()

        if len(rows) < 60:
            filtered_c.append({**item, 'filter_reason': '数据不足'})
            continue

        closes = [r[0] for r in rows]
        highs = [r[1] for r in rows]
        lows = [r[2] for r in rows]
        
        # Calculate MAs
        ma5 = np.mean(closes[:5])
        ma10 = np.mean(closes[:10])
        ma20 = np.mean(closes[:20])
        
        item['ma5'] = round(ma5, 2)
        item['ma10'] = round(ma10, 2)
        item['ma20'] = round(ma20, 2)
        
        reasons = []
        # Condition: close > MA20
        if close <= ma20:
            reasons.append("close≤MA20(%.2f)" % ma20)
        
        # Condition: MA5 > MA10
        if ma5 <= ma10:
            reasons.append("MA5(%.2f)≤MA10(%.2f)" % (ma5, ma10))

        # Condition: 周线无顶分型（可选，由 WEEKLY_TOP_FILTER 控制，默认关闭）
        if WEEKLY_TOP_FILTER:
            w_dates, w_highs, w_lows = [], [], []
            for r in reversed(rows):  # 转为时间升序
                try:
                    w_dates.append(datetime.strptime(str(r[3])[:10], "%Y-%m-%d").date())
                    w_highs.append(r[1])
                    w_lows.append(r[2])
                except Exception:
                    continue
            is_top, wdetail = _weekly_top_fractal(w_dates, w_highs, w_lows)
            item['weekly_top'] = is_top
            if is_top:
                reasons.append("周线顶分型(%s)" % ",".join(wdetail.get('weeks', [])))

        if reasons:
            item['filter_reason'] = ' + '.join(reasons)
            filtered_c.append(item)
        else:
            pool_c.append(item)
    
    conn.close()
    print("  ✅ 池C: %d 只（淘汰 %d 只）" % (len(pool_c), len(pool_b) - len(pool_c)))
    if verbose and filtered_c:
        print("  ❌ 淘汰（均线/趋势未通过）:")
        print_pool_detail("淘汰C", filtered_c, ['close', 'ma5', 'ma20', 'filter_reason'])
    return pool_c

def _market_median_amplitude(days=20):
    """全市场近 N 日平均振幅的中位数（用于候选样本不足时的替代基准）。

    每只股票先算「近 N 日日振幅均值」，再对全部股票取中位数。
    取数失败返回 None，由调用方退回固定兜底值。
    """
    db = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")
    try:
        con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
        latest = con.execute("SELECT MAX(timestamp) FROM stock_1d_hfq_kdata").fetchone()[0]
        rows = con.execute(
            "SELECT entity_id, high, low FROM stock_1d_hfq_kdata "
            "WHERE timestamp >= date(?, ?) AND low > 0",
            (latest, "-%d day" % days)).fetchall()
        con.close()
    except Exception as e:
        print("  ⚠️ 全市场振幅取数失败: %s" % e)
        return None
    agg = {}
    for eid, h, l in rows:
        agg.setdefault(eid, []).append((h - l) / l)
    vals = [sum(v) / len(v) for v in agg.values() if len(v) >= 10]
    if not vals:
        return None
    vals.sort()
    return vals[len(vals) // 2]


def step4_volatility_bull_filter(pool_c, verbose=False):
    """步骤4: 波动率过滤 + KeepBullFactor 强势基因

    返回 (pool_d, diag)。diag['status'] 用于区分「市场无标的」与「计算异常」：
        ok             全部批次计算成功
        partial_failed 部分批次失败，结果不完整（有结果但需标注）
        compute_failed 全部批次失败，结果无效
        unavailable    zvt BullFactor 无法导入
        no_candidates  无标的通过振幅过滤（正常情况）

    P0 修复（2026-12-02）：原实现用一个大 try 包住整个循环，异常被吞掉后
    bull_set 为空 → pool_d 为空 → 报告输出「今日无信号」。
    这会让人把「程序算挂了」误读成「市场没机会」，属于危险的静默失败。
    """
    print("\n[步骤4] 效率与质量过滤...")
    import sqlite3
    
    em_db = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")
    conn = sqlite3.connect(em_db)
    
    # 4.1 计算近10日平均振幅
    pool_d = []
    amplitudes = []
    filtered_by_amp = []
    
    for item in pool_c:
        eid = item['entity_id']
        rows = conn.execute("""
            SELECT high, low FROM stock_1d_hfq_kdata 
            WHERE entity_id = ? AND substr(timestamp,1,10) <= ?
            ORDER BY timestamp DESC LIMIT 10
        """, (eid, TRADE_DATE)).fetchall()
        
        if len(rows) < 10:
            filtered_by_amp.append({**item, 'filter_reason': '数据不足'})
            continue
        
        amp = np.mean([(h - l) / l for h, l in rows])
        item['amplitude'] = round(amp * 100, 2)
        amplitudes.append(amp)
    
    # 振幅阈值：
    #  - 候选样本 ≥ AMP_MIN_SAMPLE：用候选池中位数（原逻辑）
    #  - 候选样本不足：改用全市场中位数，避免小样本中位数把候选随机砍掉一半
    #  - 全市场取数失败：退回固定兜底 AMP_FLOOR_PCT
    if not amplitudes:
        amp_thresh_pct = 0.0
        amp_basis = "无有效样本，跳过振幅过滤"
    elif len(amplitudes) >= AMP_MIN_SAMPLE:
        amp_thresh_pct = float(np.median(amplitudes) * 100)
        amp_basis = "候选池中位数(样本%d)" % len(amplitudes)
    else:
        mk = _market_median_amplitude()
        if mk:
            amp_thresh_pct = mk * 100
            amp_basis = "全市场中位数(候选样本仅%d)" % len(amplitudes)
        else:
            amp_thresh_pct = AMP_FLOOR_PCT
            amp_basis = "固定兜底(样本%d,全市场取数失败)" % len(amplitudes)
    print("  → 振幅阈值: %.2f%%（基准=%s）" % (amp_thresh_pct, amp_basis))

    # 标记振幅不足的
    for item in pool_c:
        if 'amplitude' in item and item['amplitude'] < amp_thresh_pct:
            filtered_by_amp.append({**item, 'filter_reason': '振幅不足(%.2f%% < %.2f%%)' % (item['amplitude'], amp_thresh_pct)})
    
    if verbose and filtered_by_amp:
        print("  ❌ 淘汰（振幅不足）:")
        print_pool_detail("淘汰振幅", filtered_by_amp, ['amplitude', 'filter_reason'])
    
    # 4.2 强势基因检测（二买专用版）
    # 二买是回调买入，要求回调前有一波强势上涨
    # 检测过去60天内是否曾出现连续10天以上MACD多头
    print("  → 检测回调前强势基因（过去60天）...")

    eids_to_check = []
    eid_amp_map = {}
    for item in pool_c:
        if 'amplitude' in item and item['amplitude'] >= amp_thresh_pct:
            eids_to_check.append(item['entity_id'])
            eid_amp_map[item['entity_id']] = item

    bull_set = set()
    no_bull_list = []

    # P0 修复：逐批次 try/except 并累计失败批次，供上层判定结果是否可信
    batches_total = 0
    batches_failed = 0
    last_error = None
    total_batches = (len(eids_to_check) + 49) // 50

    try:
        from zvt.factors.macd.macd_factor import BullFactor
    except Exception as e:
        last_error = "BullFactor 导入失败: %s: %s" % (type(e).__name__, e)
        print("  ❌ %s" % last_error)
        conn.close()
        return [], {'status': 'unavailable', 'error': last_error,
                    'batches_total': 0, 'batches_failed': 0,
                    'amplitude_passed': len(eids_to_check)}

    import io, contextlib
    for i in range(0, len(eids_to_check), 50):
        batch = eids_to_check[i:i+50]
        batches_total += 1
        try:
            bf = BullFactor(entity_ids=batch, start_timestamp=START_DATE, end_timestamp=END_DATE, provider='em')
            with contextlib.redirect_stdout(io.StringIO()):  # 抑制zvt海量print
                bf.compute()
            if bf.factor_df is not None and len(bf.factor_df) > 0:
                for eid in bf.factor_df.index.get_level_values(0).unique():
                    s = bf.factor_df.xs(eid, level='entity_id')
                    recent = s.tail(60)
                    if 'bull' in recent.columns:
                        # Check if stock had a bull phase of 10+ days in recent 60
                        bull_days = recent['bull'].astype(int)
                        # Find max consecutive bull days
                        max_consec = 0
                        cur = 0
                        for v in bull_days:
                            if v > 0:
                                cur += 1
                                max_consec = max(max_consec, cur)
                            else:
                                cur = 0
                        item = eid_amp_map.get(eid)
                        if max_consec >= 5:  # 曾连续5天以上多头说明有强势基因
                            bull_set.add(eid)
                        elif item and verbose:
                            no_bull_list.append({**item, 'filter_reason': '强势基因不足(MACD多头最多连续%d天<5)' % max_consec})
        except Exception as e:
            batches_failed += 1
            last_error = "%s: %s" % (type(e).__name__, e)
            print("  ⚠️ 批次 %d/%d 计算失败 [%s..%s]: %s"
                  % (batches_total, total_batches, batch[0], batch[-1], last_error))
    
    if verbose and no_bull_list:
        print("  ❌ 淘汰（强势基因不足）:")
        print_pool_detail("淘汰Bull", no_bull_list, ['amplitude', 'filter_reason'])
    
    # Combine: 振幅达标 + KeepBullFactor
    for item in pool_c:
        if item['entity_id'] in bull_set:
            pool_d.append(item)
    
    conn.close()

    # 区分「市场无标的」与「计算异常」——这是 P0 修复的核心
    if not eids_to_check or total_batches == 0:
        status = 'no_candidates'
    elif batches_failed == 0:
        status = 'ok'
    elif batches_failed < batches_total:
        status = 'partial_failed'
    else:
        status = 'compute_failed'

    diag = {
        'status': status,
        'error': last_error,
        'batches_total': batches_total,
        'batches_failed': batches_failed,
        'amplitude_passed': len(eids_to_check),
    }
    print("  ✅ 池D: %d 只（KeepBullFactor通过 %d 只）| 状态=%s 失败批次=%d/%d"
          % (len(pool_d), len(bull_set), status, batches_failed, batches_total))
    return pool_d, diag

def apply_strength_filter(pool_d, threshold):
    """力度门槛：返回 (kept, dropped)。

    阈值 <= 0 时原样返回（默认关闭，保持既有输出不变）。
    缺失 strength 的条目视为不达标——宁可少推，不可把没有力度的混进来。
    """
    if not threshold or threshold <= 0:
        return list(pool_d), []
    kept, dropped = [], []
    for item in pool_d:
        s = item.get('strength')
        if s is not None and float(s) >= float(threshold):
            kept.append(item)
        else:
            dropped.append(item)
    return kept, dropped


def step5_sort(pool_d):
    """步骤5: 按fenxing_power降序"""
    print("\n[步骤5] 分型力度排序...")
    pool_d.sort(key=lambda x: x['strength'], reverse=True)
    
    for i, item in enumerate(pool_d[:10]):
        eid = item['entity_id']
        code = eid.replace("stock_sh_", "sh.").replace("stock_sz_", "sz.")
        print("  #%d %s [来源:%s] 力度:%.4f 3日涨跌:%.2f%% MA5:%.2f MA20:%.2f 振幅:%.2f%%" % 
              (i+1, code, sig_label(item), item['strength'], item.get('pct_3d', 0), item.get('ma5', 0), item.get('ma20', 0), item.get('amplitude', 0)))
    
    return pool_d

def write_new_feishu_doc(trade_date):
    """每天生成一个新飞书文档：标题=当天日期。
    内容=最近5个交易日的二买信号，最新日期置顶；最新一天按板块(main_tag)分组、
    天内按力度降序、代码带同花顺K线链接、力度分档(🔥>=0.1 ⚡>=0.05)。
    连续出现(🔁第N天)>5 的股票不再列出。
    返回 (url, ok)
    """
    try:
        token_req = requests.post("https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal", json={
            "app_id": FEISHU_APP_ID, "app_secret": FEISHU_APP_SECRET
        }, timeout=10)
        token = token_req.json()["tenant_access_token"]
        h = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}

        # 读取全部历史信号（<= trade_date）
        conn = sqlite3.connect(DB_PATH)
        rows = conn.execute("""
            SELECT trade_date, stock_code, current_price, strength,
                   pct_3d, amplitude, ma5, ma20, main_tag, signal_source FROM daily_signals
            WHERE signal_type=? AND trade_date<=? ORDER BY trade_date
        """, (SIGNAL_TYPE, trade_date)).fetchall()
        conn.close()

        # 按日期分组，保留最近5个交易日（最新置顶）
        by_date = {}
        code_dates = {}
        for td, code, price, strength, p3d, amp, ma5, ma20, tag, src in rows:
            by_date.setdefault(td, []).append(dict(code=code, price=price, strength=strength,
                pct_3d=p3d, amplitude=amp, ma5=ma5, ma20=ma20, main_tag=tag,
                signal_source=src or 'zvt'))
            code_dates.setdefault(code, set()).add(td)
        dates = sorted(by_date.keys())[-5:][::-1]

        # 名称表
        mdb = sqlite3.connect(os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db"))
        code2name = {r[0]: r[1] for r in mdb.execute("SELECT code,name FROM stock").fetchall()}
        mdb.close()

        # 连续出现天数
        def streak(code, date_str):
            s = 0
            d = date_str
            while d in code_dates.get(code, set()):
                s += 1
                d = (datetime.strptime(d, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
            return s

        # 连续出现>5 不再列出
        excluded = {c for c in code_dates if streak(c, trade_date) > 5}

        # 代码→同花顺K线链接
        def link_el(code):
            return {"text_run": {"content": code,
                    "text_element_style": {"link": {"url": "https://stockpage.10jqka.com.cn/%s/" % code}}}}

        # 力度分档
        def grade(s):
            if s is None: return ""
            if s >= 0.1: return " 🔥"
            if s >= 0.05: return " ⚡"
            return ""

        # 组装内容块
        blocks = []
        blocks.append({"block_type": 3, "heading1": {"elements": [
            {"text_run": {"content": "%s 日线二买" % trade_date}}], "style": {}}})
        blocks.append({"block_type": 2, "text": {"elements": [
            {"text_run": {"content": "最近5个交易日信号 · 最新置顶 · 最新一天按板块分组 · 点击代码看K线（同花顺）· [V3自算]=自算底分型捕捉（其余为V2 zvt信号）"}}], "style": {}}})

        for d in dates:
            items = by_date[d]
            items.sort(key=lambda x: x['strength'], reverse=True)
            mmdd = d[5:7] + "/" + d[8:10]
            blocks.append({"block_type": 4, "heading2": {"elements": [
                {"text_run": {"content": "----- %s (%d只) -----" % (mmdd, len(items))}}], "style": {}}})

            wrote = 0
            if d == dates[0]:
                # 最新一天：按板块分组
                groups = {}
                for it in items:
                    if it['code'] in excluded: continue
                    tag = it.get('main_tag') or "其他"
                    groups.setdefault(tag, []).append(it)
                ordered = sorted(groups.items(), key=lambda kv: -max(x['strength'] for x in kv[1]))
                for tag, gitems in ordered:
                    blocks.append({"block_type": 2, "text": {"elements": [
                        {"text_run": {"content": "📊 %s (%d只)" % (tag, len(gitems)),
                                      "text_element_style": {"bold": True}}}]}})
                    for it in gitems:
                        sname = code2name.get(it['code'], "")
                        st = streak(it['code'], d)
                        lab = " | 🔁第%d天" % st if st >= 2 else ""
                        src_tag = "[V3自算]" if it.get('signal_source') == 'self_bottom' else ""
                        els = [
                            link_el(it['code']),
                            {"text_run": {"content": " %s%s %s| 力度:%.4f | 收盘:%.2f%s" % (
                                sname, src_tag, grade(it['strength']), it['strength'], it['price'], lab)}}]
                        extra = []
                        if it.get('pct_3d') is not None: extra.append("3日%.2f%%" % it['pct_3d'])
                        if it.get('amplitude') is not None: extra.append("振%.2f%%" % it['amplitude'])
                        if it.get('ma20') is not None: extra.append("MA20 %.2f" % it['ma20'])
                        if extra:
                            els.append({"text_run": {"content": " | " + " | ".join(extra)}})
                        blocks.append({"block_type": 12, "bullet": {"elements": els}})
                        wrote += 1
            else:
                # 历史日期：压缩成单行
                for it in items:
                    if it['code'] in excluded: continue
                    sname = code2name.get(it['code'], "")
                    st = streak(it['code'], d)
                    lab = " | 🔁第%d天" % st if st >= 2 else ""
                    src_tag = "[V3自算]" if it.get('signal_source') == 'self_bottom' else ""
                    blocks.append({"block_type": 12, "bullet": {"elements": [
                        link_el(it['code']),
                        {"text_run": {"content": " %s%s %s| 力度:%.4f%s" % (
                            sname, src_tag, grade(it['strength']), it['strength'], lab)}}]}})
                    wrote += 1
            if wrote == 0:
                blocks.append({"block_type": 2, "text": {"elements": [
                    {"text_run": {"content": "（该日无信号）"}}], "style": {}}})

        # 创建新文档
        r = requests.post("https://open.feishu.cn/open-apis/docx/v1/documents",
                          headers=h, json={"title": "%s 日线二买" % trade_date}, timeout=15)
        res = r.json()
        if res.get("code") != 0:
            print("  ⚠️ 创建文档失败: %s" % res.get("msg"))
            return "", False
        doc_id = res["data"]["document"]["document_id"]

        # 写入内容块（每批≤40）
        for i in range(0, len(blocks), 40):
            batch = blocks[i:i+40]
            r = requests.post(
                "https://open.feishu.cn/open-apis/docx/v1/documents/%s/blocks/%s/children" % (doc_id, doc_id),
                headers=h, json={"children": batch, "index": -1}, timeout=15)
            res = r.json()
            if res.get("code") != 0:
                print("  ⚠️ 写块失败: %s" % res.get("msg"))
                return "", False

        # 授予用户编辑权限（默认必做）
        try:
            requests.post(
                "https://open.feishu.cn/open-apis/drive/v1/permissions/%s/members?type=docx" % doc_id,
                headers=h,
                json={"member_type": "openid", "member_id": "ou_2cc822893711abd9870a00bdfc782571", "perm": "edit"},
                timeout=15)
        except Exception as e:
            print("  ⚠️ 飞书文档授权失败（文档已创建，但可能无法直接打开）: %s" % e)

        return "https://bytedance.feishu.cn/docx/%s" % doc_id, True
    except Exception as e:
        print("  ⚠️ 写飞书失败:", e)
        return "", False

def format_pool_output(pool, pool_name, name_map, extra_fields=None, limit=None):
    """格式化单个池的输出，返回格式化的字符串列表"""
    lines = []
    if not pool:
        lines.append("## %s 空" % pool_name)
        return lines
    
    items = pool[:limit] if limit else pool
    for item in items:
        eid = item['entity_id']
        code = eid.replace("stock_sh_", "").replace("stock_sz_", "")
        name = name_map.get(eid, name_map.get(code, ''))
        
        parts = ["- %s %s" % (code, name)]
        # 信号来源标记（V2=zvt底分型, V3=自算底分型）
        parts.append("来源=%s" % sig_label(item))
        if extra_fields:
            for f in extra_fields:
                v = item.get(f)
                if v is not None:
                    if isinstance(v, (int, float)):
                        parts.append("%s=%.2f" % (f, v))
                    else:
                        parts.append("%s=%s" % (f, v))
        # 出现信号日期
        parts.append("出现信号日期=" + TRADE_DATE)
        lines.append("## %s %s" % (pool_name, " ".join(parts)))
    
    if limit and len(pool) > limit:
        lines.append("## %s ... 共%d只" % (pool_name, len(pool)))
    return lines

def main():
    print("=" * 60)
    print("日线二买量化增强策略 v1")
    print("日期: %s" % datetime.now().strftime("%Y-%m-%d %H:%M"))
    print("=" * 60)
    
    # Load entities
    print("\n[准备] 加载股票列表...")
    entities = get_entity_ids()
    print("  → %d 只主板+创业板" % len(entities))
    
    # Build name map: entity_id -> stock_name, code -> stock_name
    name_map = {}
    for code, name, eid in entities:
        name_map[eid] = name
        name_map[code] = name
    
    # Collection for formatted output
    output_lines = []
    output_lines.append("# 日线二买筛选报告 - %s" % TRADE_DATE)
    
    # No limit - scan all stocks

    # 因子层防退化：删掉最近 N 个交易日的因子行，强制 zvt 重算
    # （进行中的笔会把 NULL 分型永久固化，不重算池A 会逐日变少）
    refresh_recent_zen_factors()

    # 扫描前先验因子库覆盖率：写库失败会让当日只剩几百只，结果是假的「无信号」
    try:
        cov_n, cov_ratio, cov_anchor = check_factor_coverage(END_DATE, len(entities))
        print("\n[因子库] 锚点 %s 覆盖 %d/%d 只（%.0f%%），目标日 %s 待本次计算"
              % (cov_anchor, cov_n, len(entities), cov_ratio * 100, END_DATE))
    except Exception as exc:  # noqa: BLE001
        output_lines.append("\n## 结论 ⚠️ 因子库不完整，本次结果无效（非市场无信号）")
        output_lines.append("- 原因：%s" % exc)
        output_lines.append("- 处理建议：先补因子库（backfill_zen_tail.py 或全量重建），再重跑；本次未写入信号库")
        print("\n".join(output_lines))
        write_status("FACTOR_COVERAGE_LOW | %s" % exc)
        return

    # Step 1
    pool_a, diag_a = step1_zen_bottom(entities)
    RUN_STATE["pools"]["A"] = len(pool_a)
    verbose = len(pool_a) < 10
    output_lines.extend(format_pool_output(pool_a, "池A（二买结构）", name_map, ['strength', 'close']))

    # 与步骤4同口径：扫描失败不能伪装成「今日无信号」
    if diag_a['status'] in ('compute_failed', 'unavailable'):
        output_lines.append("\n## 结论 ⚠️ 步骤1 计算异常，本次结果无效（非市场无信号）")
        output_lines.append("- 异常原因：%s" % (diag_a.get('error') or '未知'))
        output_lines.append("- 失败批次：%d/%d" % (diag_a['batches_failed'], diag_a['batches_total']))
        output_lines.append("- 处理建议：该交易日结果作废，修复后需重跑；本次未写入信号库")
        print("\n".join(output_lines))
        write_status("COMPUTE_FAIL | step1 | %d/%d批次失败 | %s"
                     % (diag_a['batches_failed'], diag_a['batches_total'], diag_a.get('error') or ''))
        return

    if diag_a['status'] == 'partial_failed':
        output_lines.append("\n## ⚠️ 步骤1 有 %d/%d 批次扫描失败，池A 可能漏股，结果仅供参考"
                            % (diag_a['batches_failed'], diag_a['batches_total']))

    if not pool_a:
        output_lines.append("\n## 结论 今日无信号（池A为空）")
        print("\n".join(output_lines))
        write_status("NO_SIGNAL")
        return
    
    # Step 2
    pool_b = step2_short_term_filter(pool_a, {e[2]: e for e in entities}, verbose=verbose)
    RUN_STATE["pools"]["B"] = len(pool_b)
    output_lines.append("## 池B（3日涨幅过滤）淘汰=%d只" % (len(pool_a) - len(pool_b)))
    output_lines.extend(format_pool_output(pool_b, "池B（3日涨幅<10%）", name_map, ['strength', 'pct_3d', 'close']))
    if not pool_b:
        output_lines.append("\n## 结论 今日无信号（池B为空）")
        print("\n".join(output_lines))
        write_status("NO_SIGNAL")
        return

    # Step 2b: 量能确认（回调缩量 + 企稳放量），可用 VOL_CONFIRM=0 关闭
    if VOL_CONFIRM:
        pool_b, vol_stats = step_volume_confirm(pool_b, verbose=verbose)
        RUN_STATE["pools"]["B2"] = len(pool_b)
        output_lines.append("## 池B2（量能确认）淘汰=%d只（数据不足放行 %d）"
                            % (vol_stats['eliminated'], vol_stats['insufficient']))
        output_lines.extend(format_pool_output(
            pool_b, "池B2（缩量回调+企稳放量）", name_map,
            ['strength', 'vol_shrink', 'vol_expand', 'close']))
        if not pool_b:
            output_lines.append("\n## 结论 今日无信号（量能确认为空）")
            print("\n".join(output_lines))
            write_status("NO_SIGNAL")
            return

    # Step 3
    pool_c = step3_trend_ma_filter(pool_b, verbose=verbose)
    RUN_STATE["pools"]["C"] = len(pool_c)
    output_lines.append("## 池C（均线+趋势过滤）淘汰=%d只" % (len(pool_b) - len(pool_c)))
    output_lines.extend(format_pool_output(pool_c, "池C（MA5>MA10+站上MA20）", name_map, ['strength', 'close', 'ma5', 'ma20']))
    if not pool_c:
        output_lines.append("\n## 结论 今日无信号（池C为空）")
        print("\n".join(output_lines))
        write_status("NO_SIGNAL")
        return
    
    # Step 4
    pool_d, diag = step4_volatility_bull_filter(pool_c, verbose=verbose)
    RUN_STATE["pools"]["D"] = len(pool_d)
    output_lines.append("## 池D（强势基因+振幅过滤）淘汰=%d只" % (len(pool_c) - len(pool_d)))
    output_lines.extend(format_pool_output(pool_d, "池D（KeepBull+振幅通过）", name_map, ['strength', 'amplitude', 'close']))

    # P0 修复：计算异常与「市场无信号」必须区分。
    # 异常时结果无效——不写库、不报 NO_SIGNAL，避免把程序故障误读成市场没机会。
    if diag['status'] in ('compute_failed', 'unavailable'):
        output_lines.append("\n## 结论 ⚠️ 计算异常，本次结果无效（非市场无信号）")
        output_lines.append("- 异常原因：%s" % (diag.get('error') or 'BullFactor 不可用'))
        output_lines.append("- 失败批次：%d/%d" % (diag['batches_failed'], diag['batches_total']))
        output_lines.append("- 处理建议：该交易日结果作废，修复后需重跑；本次未写入信号库")
        print("\n".join(output_lines))
        write_status("COMPUTE_FAIL | step4 | %d/%d批次失败 | %s"
                     % (diag['batches_failed'], diag['batches_total'], diag.get('error') or ''))
        return

    if diag['status'] == 'partial_failed' and pool_d:
        output_lines.append(
            "\n## ⚠️ 结果不完整：%d/%d 批次计算失败（%s），池D可能漏股，仅供参考"
            % (diag['batches_failed'], diag['batches_total'], diag.get('error') or ''))

    if not pool_d:
        if diag['status'] == 'partial_failed':
            output_lines.append(
                "\n## 结论 ⚠️ 无候选，但计算不完整（%d/%d 批次失败），不能判定为市场无信号"
                % (diag['batches_failed'], diag['batches_total']))
            print("\n".join(output_lines))
            write_status("PARTIAL_FAIL_NO_SIGNAL | %d/%d批次失败"
                         % (diag['batches_failed'], diag['batches_total']))
        else:
            output_lines.append("\n## 结论 今日无信号（池D为空）")
            print("\n".join(output_lines))
            write_status("NO_SIGNAL")
        return
    
    # Step 4.5: 力度门槛（默认关闭；只影响最终输出，池 A-D 漏斗仍保留全量便于诊断）
    if MIN_STRENGTH > 0:
        before_n = len(pool_d)
        kept, dropped = apply_strength_filter(pool_d, MIN_STRENGTH)
        dropped_n = before_n - len(kept)
        RUN_STATE["strength"] = {"min": MIN_STRENGTH, "before": before_n,
                                 "dropped": dropped_n, "after": len(kept)}
        output_lines.append("## 力度门槛 淘汰=%d只（阈值 %.3f，池D %d → %d）"
                            % (dropped_n, MIN_STRENGTH, before_n, len(kept)))
        if not kept:
            output_lines.append("\n## 结论 今日无候选：池D %d 只全部低于力度门槛 %.3f（非市场无信号）"
                                % (before_n, MIN_STRENGTH))
            print("\n" + "\n".join(output_lines) + "\n")
            write_status("NO_SIGNAL_STRENGTH | 池D=%d 全部 < %.3f" % (before_n, MIN_STRENGTH))
            return
        pool_d = kept

    # Step 5: Sort
    final = step5_sort(pool_d)
    RUN_STATE["pools"]["E"] = len(final)
    # 因子在 hfq 上算，但候选的展示价与落库价必须是真实成交价
    final = rescale_to_raw(final, TRADE_DATE)
    output_lines.append("\n> 价格口径：池A-D 显示后复权价（仅诊断用），池E 与落库为真实成交价")
    output_lines.append("## 池E（最终候选-力度排序）共%d只" % len(final))
    output_lines.extend(format_pool_output(final, "池E（推荐）", name_map, 
        ['strength', 'pct_3d', 'close', 'ma5', 'ma20', 'amplitude'], limit=10))
    
    # 结论
    if final:
        top = final[0]
        tcode = top['entity_id'].replace("stock_sh_", "").replace("stock_sz_", "")
        tname = name_map.get(top['entity_id'], '')
        output_lines.append("\n## 结论 今日候选%d只，首推%s %s，力度%.4f" % (len(final), tcode, tname, top['strength']))
    else:
        output_lines.append("\n## 结论 今日无信号")
    
    # Print full report to stdout
    print("\n" + "\n".join(output_lines) + "\n")
    
    # Write to DB
    print("[输出] 写入数据库...")
    conn = sqlite3.connect(DB_PATH)
    trade_date = TRADE_DATE

    # 表迁移（幂等）：daily_signals 增加分析用字段
    #   signal_source   V2=zvt / V3=自算
    #   signal_date     底分型确认日（量能标定必需，否则无法复现）
    #   vol_shrink      回调缩量比
    #   vol_expand      企稳放量比
    try:
        cols = [r[1] for r in conn.execute("PRAGMA table_info(daily_signals)").fetchall()]
        for col, decl in (('signal_source', 'TEXT'), ('signal_date', 'TEXT'),
                          ('vol_shrink', 'REAL'), ('vol_expand', 'REAL')):
            if col not in cols:
                conn.execute("ALTER TABLE daily_signals ADD COLUMN %s %s" % (col, decl))
                print("[输出] 已迁移: daily_signals 增加 %s 列" % col)
        conn.commit()
    except Exception as e:
        print("[输出] ⚠️ 表迁移失败:", e)

    # 幂等:先清当日旧信号,避免重跑残留(INSERT OR REPLACE 不删多余行)
    conn.execute("DELETE FROM daily_signals WHERE trade_date=? AND signal_type=?", (trade_date, SIGNAL_TYPE))
    conn.commit()
    
    # 连续出现判断（2026-12-02 重写，解决三个问题）：
    #  1) 不再按 signal_type 过滤——库里有 '底分型'/'日线二买' 两套历史标签，只认其一会断档
    #  2) 窗口以 trade_date 为基准（原来用 datetime.now()，补跑历史日期会错位）
    #  3) 间隔与连续天数都按「交易日」计算（原来用自然日，跨周末会误判）
    _em_db = os.path.expanduser("~/zvt-home/data/em/em_stock_1d_hfq_kdata.db")
    trade_days = []
    try:
        _em = sqlite3.connect("file:%s?mode=ro" % _em_db, uri=True)
        trade_days = [r[0] for r in _em.execute(
            "SELECT DISTINCT substr(timestamp,1,10) FROM stock_1d_hfq_kdata "
            "WHERE timestamp < ? ORDER BY timestamp DESC LIMIT 30",
            (trade_date + " 23:59:59",)).fetchall()]
        _em.close()
    except Exception as e:
        print("  ⚠️ 交易日历读取失败，连续标记退回自然日: %s" % e)

    _td = datetime.strptime(trade_date, "%Y-%m-%d")
    _win_start = (_td - timedelta(days=15)).strftime("%Y-%m-%d")
    code_dates = {}
    for cd, dt in conn.execute(
            "SELECT stock_code, trade_date FROM daily_signals "
            "WHERE trade_date < ? AND trade_date >= ?",
            (trade_date, _win_start)).fetchall():
        code_dates.setdefault(cd, set()).add(dt)
    
    inserted = 0
    insert_failed = []

    # 板块映射表只打开一次（原实现是每只股票开一次 sqlite 连接）
    try:
        _mdb = sqlite3.connect(
            "file:%s?mode=ro" % os.path.expanduser("~/zvt-home/data/em/em_stock_meta.db"), uri=True)
        tag_map = {r[0]: r[1] for r in _mdb.execute("SELECT code, main_tag FROM stock_industry").fetchall()}
        _mdb.close()
    except Exception as e:
        print("  ⚠️ 板块映射读取失败，main_tag 将为空: %s" % e)
        tag_map = {}

    for i, item in enumerate(final):
        eid = item['entity_id']
        if eid.startswith("stock_sh_"):
            code, exchange = eid.replace("stock_sh_", ""), "sh"
        elif eid.startswith("stock_sz_"):
            code, exchange = eid.replace("stock_sz_", ""), "sz"
        else:
            continue
        
        # 计算持续标记（按交易日，不再用自然日）
        prev_set = code_dates.get(code, set())
        if not prev_set:
            item['streak_label'] = "🆕 新出现"
        else:
            last_prev = max(prev_set)
            if trade_days:
                try:
                    gap = trade_days.index(last_prev)  # 0 = 上一个交易日
                except ValueError:
                    gap = (datetime.strptime(trade_date, "%Y-%m-%d")
                           - datetime.strptime(last_prev, "%Y-%m-%d")).days
            else:
                gap = (datetime.strptime(trade_date, "%Y-%m-%d")
                       - datetime.strptime(last_prev, "%Y-%m-%d")).days

            if gap <= STREAK_MAX_GAP_TRADE_DAYS:
                streak = 1
                for d in (trade_days[gap + 1:] if trade_days else []):
                    if d in prev_set:
                        streak += 1
                    else:
                        break
                item['streak_label'] = "🔁 第%d天" % (streak + 1)
            else:
                item['streak_label'] = "⏪ 曾出现"
        
        # 行业/板块（映射表已在循环外一次性读取）
        main_tag = tag_map.get(code)

        try:
            conn.execute("""
                INSERT OR REPLACE INTO daily_signals
                (trade_date, stock_code, stock_name, exchange,
                 current_price, strength, pct_3d, amplitude, ma5, ma20, main_tag,
                 signal_type, data_source, signal_source,
                 signal_date, vol_shrink, vol_expand)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """, (trade_date, code, '', exchange, item['close'],
                  item['strength'], item.get('pct_3d'), item.get('amplitude'),
                  item.get('ma5'), item.get('ma20'), main_tag,
                  SIGNAL_TYPE, '日线二买策略', item.get('signal_source', 'zvt'),
                  item.get('signal_date'), item.get('vol_shrink'), item.get('vol_expand')))
            inserted += 1
        except Exception as e:
            insert_failed.append((code, "%s: %s" % (type(e).__name__, e)))

    conn.commit()
    conn.close()

    # 写库完整性校验：写失败必须暴露，不能把残缺结果当成功
    if insert_failed:
        print("  ⚠️ 写库失败 %d/%d 条: %s" % (len(insert_failed), len(final), insert_failed[:3]))
        write_status("DB_WRITE_FAIL | %d/%d 条写入失败 | %s"
                     % (len(insert_failed), len(final), insert_failed[0][1]))
        return
    if inserted != len(final):
        print("  ⚠️ 写库数量不一致: 期望 %d，实际 %d" % (len(final), inserted))
        write_status("DB_WRITE_FAIL | 数量不一致 期望%d 实际%d" % (len(final), inserted))
        return
    
    # Write to a NEW Feishu doc each day (last 5 trading days review)
    # 补历史日期时用 SKIP_FEISHU_DOC=1 跳过，避免一次生成几十份文档
    if os.environ.get("SKIP_FEISHU_DOC") == "1":
        doc_url, feishu_ok = "", True   # 补数跳过文档不算失败，status 记为 ok
        print("\n[输出] 已跳过飞书文档（SKIP_FEISHU_DOC=1）")
    else:
        doc_url, feishu_ok = write_new_feishu_doc(trade_date)
    RUN_STATE["doc_url"] = doc_url if feishu_ok else ""

    print("\n✅ 完成! 池E: %d 只候选" % len(final))
    if feishu_ok:
        print("📄 文档: %s" % doc_url)
        write_status(doc_url)
    else:
        write_status("FEISHU_FAIL")
    print("  Top 5:")
    for item in final[:5]:
        eid = item['entity_id']
        code = eid.replace("stock_sh_", "").replace("stock_sz_", "")
        name = name_map.get(eid, name_map.get(code, ''))
        tag = item.get('streak_label', '')
        print("    %s %s | 力度:%.4f | 3日:%.2f%% | MA5:%.2f MA20:%.2f %s" % 
              (code, name, item['strength'], item.get('pct_3d', 0), item.get('ma5', 0), item.get('ma20', 0), tag))

if __name__ == "__main__":
    main()
