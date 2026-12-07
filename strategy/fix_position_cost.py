"""按流水重算所有持仓的均价/数量/已实现盈亏。

用途：修复历史上「改了手续费但没重算」导致的 avg_cost 偏差。
跑法：cd backend && python3 ../strategy/fix_position_cost.py
"""

import sys

sys.path.insert(0, "/home/ubuntu/quant-agent-lab/backend")

from app.api.positions import _recalc
from app.db.models import Position
from app.db.session import session_scope


def main() -> None:
    with session_scope() as db:
        rows = db.query(Position).all()
        for row in rows:
            before = (round(row.avg_cost, 6), row.quantity, round(row.realized_pnl, 2))
            _recalc(db, row)
            after = (round(row.avg_cost, 6), row.quantity, round(row.realized_pnl, 2))
            flag = "" if before == after else "  ← 已修正"
            print(f"{row.stock_code} {row.stock_name}: 均价 {before[0]} -> {after[0]} | "
                  f"数量 {before[1]} -> {after[1]} | 已实现 {before[2]} -> {after[2]}{flag}")


if __name__ == "__main__":
    main()
