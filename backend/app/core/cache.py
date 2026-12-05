"""两级缓存：进程内存 + 磁盘，按交易时段决定 TTL。

设计目标
--------
* **按数据变化频率分级**，不搞统一 TTL：日频数据收盘后锁定，盘中数据几十秒
* **跨重启存活**：落盘到 `backend/.cache/<namespace>/<key>.json`
* **不静默返回陈旧数据**：命中时把 `age_s / hit / source` 一起返回给调用方
* **可强制刷新**：`refresh=True` 绕过两级缓存

TTL 分三档
----------
| kind | 盘中 | 收盘后 |
|---|---|---|
| `daily`（日频聚合） | 60s | 锁定到次日 09:15 |
| `intraday`（实时价） | 30s | 锁定到次日 09:15 |
| `static`（行业映射等） | 24h | 24h |

⚠️ 交易时段判断**不识别法定节假日**：节假日会被当成「收盘」，
日频数据本来就不更新，影响可忽略；盘中短 TTL 在节假日也不会造成错误数据。
"""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime, time as dtime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

CST = timezone(timedelta(hours=8))
CACHE_ROOT = Path(__file__).resolve().parents[2] / ".cache"

_lock = threading.Lock()
_mem: dict[str, tuple[float, Any]] = {}


def now_cst() -> datetime:
    return datetime.now(CST)


def is_trading_session(moment: datetime | None = None) -> bool:
    moment = moment or now_cst()
    if moment.weekday() >= 5:
        return False
    return dtime(9, 15) <= moment.time() <= dtime(15, 5)


def seconds_until_next_open(moment: datetime | None = None) -> float:
    """到下一个交易日 09:15 的秒数（跳过周末，不含法定节假日）。"""
    moment = moment or now_cst()
    target = moment.replace(hour=9, minute=15, second=0, microsecond=0)
    if moment >= target:
        target += timedelta(days=1)
    while target.weekday() >= 5:
        target += timedelta(days=1)
    return max(60.0, (target - moment).total_seconds())


def ttl_for(kind: str, moment: datetime | None = None) -> float:
    if kind == "static":
        return 24 * 3600
    if is_trading_session(moment):
        return 60.0 if kind == "daily" else 30.0
    return seconds_until_next_open(moment)


def _path(namespace: str, key: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in key)
    return CACHE_ROOT / namespace / f"{safe}.json"


def _read_disk(namespace: str, key: str) -> tuple[float, Any] | None:
    p = _path(namespace, key)
    if not p.is_file():
        return None
    try:
        payload = json.loads(p.read_text(encoding="utf-8"))
        return float(payload["ts"]), payload["value"]
    except Exception:  # noqa: BLE001 - 缓存损坏就当作未命中
        return None


def _write_disk(namespace: str, key: str, ts: float, value: Any) -> None:
    p = _path(namespace, key)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"ts": ts, "value": value}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)          # 原子替换，避免读到半个文件
    except Exception:  # noqa: BLE001 - 落盘失败不影响本次返回
        pass


def memo(
    namespace: str,
    key: str,
    loader: Callable[[], Any],
    *,
    kind: str = "daily",
    disk: bool = True,
    refresh: bool = False,
) -> tuple[Any, dict[str, Any]]:
    """取缓存；未命中调用 loader 并写回。返回 (value, meta)。"""
    cache_key = f"{namespace}:{key}"
    ttl = ttl_for(kind)
    started = time.time()

    if not refresh:
        with _lock:
            hit = _mem.get(cache_key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1], {"hit": True, "source": "memory",
                            "age_s": round(time.time() - hit[0], 1), "ttl_s": ttl}

        if disk:
            disk_hit = _read_disk(namespace, key)
            if disk_hit and time.time() - disk_hit[0] < ttl:
                with _lock:
                    _mem[cache_key] = disk_hit
                return disk_hit[1], {"hit": True, "source": "disk",
                                     "age_s": round(time.time() - disk_hit[0], 1), "ttl_s": ttl}

    value = loader()
    stamp = time.time()
    with _lock:
        _mem[cache_key] = (stamp, value)
    if disk:
        _write_disk(namespace, key, stamp, value)
    return value, {"hit": False, "source": "compute",
                   "age_s": 0.0, "ttl_s": ttl, "compute_ms": round((stamp - started) * 1000)}


def clear(namespace: str | None = None) -> int:
    """清空内存 + 磁盘缓存，返回删除的文件数。"""
    global _mem
    with _lock:
        if namespace:
            _mem = {k: v for k, v in _mem.items() if not k.startswith(f"{namespace}:")}
        else:
            _mem = {}
    target = CACHE_ROOT / namespace if namespace else CACHE_ROOT
    count = 0
    if target.exists():
        for p in target.rglob("*.json"):
            try:
                p.unlink()
                count += 1
            except OSError:
                pass
    return count
