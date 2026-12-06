#!/usr/bin/env bash
# 补齐 daily_signals 缺失的交易日。
# 用 FAST_POOL_A=1（直接读因子库，不重算）把单日耗时从 ~40 分钟压到分钟级。
# 用 SKIP_FEISHU_DOC=1 跳过每日文档，避免一次刷几十份。
set -uo pipefail
cd /home/ubuntu/zvt-home || exit 1

DATES="$*"
if [ -z "$DATES" ]; then
  echo "用法: ./backfill_signals.sh 2026-09-01 2026-09-02 ..."
  exit 1
fi

ok=0; fail=0
for d in $DATES; do
  echo "[$(date '+%H:%M:%S')] 补 $d ..." >&2
  FAST_POOL_A=1 SKIP_FEISHU_DOC=1 TRADE_DATE="$d" END_DATE="$d" \
    /home/ubuntu/.hermes/hermes-agent/venv/bin/python daily_er_mai.py \
    > /dev/null 2>> "logs/backfill_${d}.err"
  rc=$?
  if [ $rc -eq 0 ]; then
    ok=$((ok+1))
  else
    fail=$((fail+1)); echo "  ❌ $d 失败 rc=$rc" >&2
  fi
  if [ $((ok % 10)) -eq 0 ]; then
    echo "  进度: 成功 $ok 失败 $fail" >&2
  fi
done
echo "[$(date '+%H:%M:%S')] 完成: 成功 $ok 失败 $fail" >&2
