#!/usr/bin/env bash
# 等因子库全量重建结束后，自动跑一次带力度门槛的信号（12-03）。
# 用途：验证 MIN_STRENGTH 端到端是否生效（池E 缩小、状态/快照正确）。
set -uo pipefail
cd /home/ubuntu/zvt-home || exit 1

echo "[$(date '+%F %T')] 等待重建结束..."
while pgrep -f "python rebuild_zen.py" > /dev/null; do
  sleep 60
done
echo "[$(date '+%F %T')] 重建已结束，开始跑信号"

MIN_STRENGTH=0.10 ./run_er_mai.sh 2026-12-03 2>> logs/er_mai_thr2.err \
  | grep --line-buffered -E "步骤|池[A-E]:|门槛|结论|完成|错误|失败|因子库" \
  > logs/er_mai_thr2.log

echo "[$(date '+%F %T')] 信号跑完 rc=$?"
