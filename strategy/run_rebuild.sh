#!/usr/bin/env bash
# 重建 zen 因子库包装脚本
set -uo pipefail
cd /home/ubuntu/zvt-home || exit 1
source /home/ubuntu/.hermes/hermes-agent/venv/bin/activate
echo "[$(date '+%F %T')] ===== rebuild start ====="
python3 rebuild_zen.py "$@"
rc=$?
echo "[$(date '+%F %T')] ===== rebuild end rc=$rc ====="
exit $rc
