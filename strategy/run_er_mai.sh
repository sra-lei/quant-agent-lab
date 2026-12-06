#!/usr/bin/env bash
# 手动跑一版日线二买（指定交易日），用于验证改动后的输出。
# 用法: ./run_er_mai.sh [YYYY-MM-DD]
set -uo pipefail
cd /home/ubuntu/zvt-home || exit 1
source /home/ubuntu/.hermes/hermes-agent/venv/bin/activate
export TRADE_DATE="${1:-$(date +%Y-%m-%d)}"
export END_DATE="$TRADE_DATE"
echo "[$(date '+%F %T')] ===== start TRADE_DATE=$TRADE_DATE ====="
python3 daily_er_mai.py
rc=$?
echo "[$(date '+%F %T')] ===== end rc=$rc ====="
exit $rc
