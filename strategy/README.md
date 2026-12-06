# 策略与数据脚本

> 从 `~/zvt-home` 同步过来的运行时脚本，纳入版本控制防止机器故障丢失。

## 目录说明

| 文件 | 用途 |
|---|---|
| `daily_er_mai.py` | **主策略**：日线二买选股（分型 → 过滤 → 力度 → 写库 → 飞书文档） |
| `run_er_mai.sh` | 主策略的启动入口（注入参数、日志重定向） |
| `replay_er_mai.py` | 两年信号回放，产出 `data/replay_signals.csv` |
| `backtest_trade.py` | 交易回测（T+1 开盘买入、止损、随机对照） |
| `sweep_exit.py` | 出场参数扫描（止损 × 持有期 × 止盈，80 组） |
| `check_entry.py` | 入场端检验（r1/r3、MAE/MFE 与随机对照） |
| `rebuild_zen.py` | 全量重建缠论因子库 |
| `backfill_*.py` / `catchup_*.py` | 历史信号与因子回补 |
| `sync_hfq.py` | 双表重建（后复权 + 不复权） |
| `sync_new_boards.py` | 补科创(688)/北交(920)历史日线 |
| `build_industry_map.py` | 申万行业映射构建 |
| `calibrate_volume.py` | 量能确认阈值标定 |
| `check_*.py` / `test_*.py` | 校验与自检脚本 |
| `resources/` | 行业映射字典、zvt 日志配置 |
| `config.json` | zvt 运行配置（无密钥） |

## 运行位置

**脚本实际运行目录仍是 `~/zvt-home`**，这里是一份版本化镜像，因为：

* 定时任务、cron、shell 入口都指向 `~/zvt-home`
* 数据文件（3.4GB 日线库、731MB 因子库）不进仓库

也正因为如此，改完脚本要**双向同步**：

```bash
# 在 ~/zvt-home 改完后，同步进仓库
rsync -a --include='*.py' --include='*.sh' --include='config.json' \
      --include='resources/' --include='resources/**' --exclude='*' \
      ~/zvt-home/ ~/quant-agent-lab/strategy/

# 或者反过来：从仓库恢复到运行目录
rsync -a --exclude='.env' --exclude='data/' --exclude='logs/' \
      ~/quant-agent-lab/strategy/ ~/zvt-home/
```

## 不进仓库的东西

| 项 | 原因 |
|---|---|
| `.env` | 飞书 App Secret、复要 API Key |
| `data/`（3.4GB） | 日线库、因子库、信号库 |
| `logs/`（680MB） | 跑批日志，含大量 stdout |
| `__pycache__/`、`tmp/`、`ui/` | 生成物 / 空目录 |
| `detail_*.json`、`final_*.json`、`ctx_*.json` | 中间数据快照，单文件可达 MB 级 |

## 依赖环境

脚本依赖本机 `~/zvt-home` 下的数据库与 `~/.hermes/hermes-agent/venv` 的 Python 环境
（zvt 0.13.5 + pandas）。跨机器重建见 `docs/` 下的数据同步说明。

## 注意

* 这批脚本是**长期演进的运行时工具**，命名与结构不统一（`catchup_0807` 这类是历史一次性脚本）
* 部分脚本会写库（`trade_signals.db`、因子库），跑之前确认没有并发写
* 日志纪律：zvt 的 DataFrame 会打到 stdout，长任务务必 `> /dev/null 2>> logs/xxx.err`
