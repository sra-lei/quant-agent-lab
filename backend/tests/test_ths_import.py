"""交割单导入的解析与落库测试（不联网、不碰生产库）。"""

from __future__ import annotations

import csv
import io

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from contextlib import contextmanager

from app.db.models import Base, Position, PositionTrade
from app.importers import ths_import
from app.importers.ths_import import apply_import
from app.importers.ths_statement import StatementError, parse_statement

HEADER = ["成交日期", "证券代码", "证券名称", "操作", "成交数量", "成交均价", "成交金额", "手续费", "印花税", "过户费"]

SAMPLE_ROWS = [
    ["资金账号", "12345678"],
    ["姓名", "刘磊"],
    ["统计日期", "2023-10-01 至 2023-11-30"],
    HEADER,
    ["20231030", "600519", "贵州茅台", "证券买入", "100", "1532.88", "153288.00", "15.33", "0.00", "0.15"],
    ["20231101", "600519", "贵州茅台", "证券卖出", "100", "1600.00", "160000.00", "16.00", "80.00", "0.16"],
    ["20231102", "000001", "平安银行", "申购", "100", "10.00", "1000.00", "0", "0", "0"],
    ["20231103", "300750", "宁德时代", "证券买入", "200", "180.50", "36100.00", "5.00", "0.00", "0.04"],
    ["20231106", "300750", "宁德时代", "证券买入", "100", "175.00", "17500.00", "5.00", "0.00", "0.02"],
    ["20231107", "300750", "宁德时代", "证券卖出", "50", "190.00", "9500.00", "5.00", "4.75", "0.01"],
]


def _csv_bytes(rows: list[list[str]], encoding: str) -> bytes:
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return buf.getvalue().encode(encoding)


@pytest.fixture()
def db_session(monkeypatch):
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    @contextmanager
    def scope():
        db = Session()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    monkeypatch.setattr(ths_import, "session_scope", scope)
    monkeypatch.setattr(ths_import.repo, "names", lambda codes: {})
    return scope


def test_parse_gbk_csv_with_preamble():
    parsed = parse_statement(_csv_bytes(SAMPLE_ROWS, "gbk"), "交割单.csv")

    assert len(parsed.rows) == 5
    assert [r.side for r in parsed.rows] == ["buy", "sell", "buy", "buy", "sell"]
    assert parsed.rows[0].trade_date == "2023-10-30"
    # 手续费 = 佣金 + 印花税 + 过户费
    assert parsed.rows[0].fee == pytest.approx(15.48)
    assert parsed.rows[0].price == pytest.approx(1532.88)
    # 申购不是买卖，单独记一条跳过
    assert parsed.skipped and "非买卖业务" in parsed.skipped[0]["reason"]


def test_parse_rejects_non_statement():
    with pytest.raises(StatementError):
        parse_statement(b"foo,bar\n1,2\n", "x.csv")


def test_dry_run_does_not_write(db_session):
    parsed = parse_statement(_csv_bytes(SAMPLE_ROWS, "utf-8"), "s.csv")
    result = apply_import(parsed.rows, parsed.warnings, parsed.skipped, dry_run=True)

    assert result["summary"]["imported"] == 5
    with db_session() as db:
        assert db.query(Position).count() == 0
        assert db.query(PositionTrade).count() == 0


def test_import_builds_positions_from_trades(db_session):
    parsed = parse_statement(_csv_bytes(SAMPLE_ROWS, "utf-8"), "s.csv")
    result = apply_import(parsed.rows, parsed.warnings, parsed.skipped, dry_run=False)
    assert result["summary"]["imported"] == 5
    assert result["summary"]["created_positions"] == 2

    with db_session() as db:
        closed = db.query(Position).filter(Position.stock_code == "600519").one()
        assert closed.status == "closed"
        assert closed.quantity == 0
        # 含费成本
        assert closed.avg_cost == pytest.approx(1533.035, abs=0.001)
        # (1600 - 1533.035) * 100 - 96.16
        assert closed.realized_pnl == pytest.approx(6600.36, abs=0.5)

        holding = db.query(Position).filter(Position.stock_code == "300750").one()
        assert holding.status == "holding"
        assert holding.quantity == 250
        assert holding.avg_cost == pytest.approx(178.70, abs=0.01)
        assert holding.realized_pnl == pytest.approx(555.23, abs=0.5)


def test_reimport_is_idempotent(db_session):
    parsed = parse_statement(_csv_bytes(SAMPLE_ROWS, "utf-8"), "s.csv")
    apply_import(parsed.rows, parsed.warnings, parsed.skipped, dry_run=False)
    again = apply_import(parsed.rows, parsed.warnings, parsed.skipped, dry_run=False)

    assert again["summary"]["imported"] == 0
    assert again["summary"]["duplicate"] == 5
    with db_session() as db:
        assert db.query(PositionTrade).count() == 5


def test_sell_without_position_is_skipped(db_session):
    rows = [
        ["成交日期", "证券代码", "证券名称", "操作", "成交数量", "成交均价", "手续费"],
        ["20231201", "000858", "五粮液", "证券卖出", "100", "150.00", "5.00"],
    ]
    parsed = parse_statement(_csv_bytes(rows, "utf-8"), "s.csv")
    result = apply_import(parsed.rows, parsed.warnings, parsed.skipped, dry_run=False)

    assert result["summary"]["imported"] == 0
    assert result["summary"]["skipped"] >= 1
    with db_session() as db:
        assert db.query(Position).count() == 0


def test_xls_that_is_actually_gbk_tsv():
    """.xls 扩展名但内容是 GBK 制表符文本——券商导出的常见形态，必须按文本解析。"""
    header = "\t".join(["成交日期", "成交时间", "证券代码", "证券名称", "操作", "成交数量", "成交均价", "成交金额", "手续费", "印花税", "过户费"])
    row = "\t".join(["20261208", "13:56:06", "301655", "绿控传动", "证券买入", "1000.000", "17.170", "17170.000", "5.000", "0.000", "0.000"])
    content = (header + "\r\n" + row + "\r\n").encode("gbk")

    parsed = parse_statement(content, "table-year.xls")
    assert len(parsed.rows) == 1
    assert parsed.rows[0].stock_code == "301655"
    assert parsed.rows[0].side == "buy"


def test_negative_quantity_uses_absolute_value():
    rows = [
        ["成交日期", "证券代码", "证券名称", "操作", "成交数量", "成交均价", "手续费"],
        ["20261208", "301655", "绿控传动", "证券卖出", "-2300.000", "17.170", "5.00"],
        ["20261204", "301655", "绿控传动", "证券买入", "3300.000", "17.415", "0.00"],
    ]
    parsed = parse_statement(_csv_bytes(rows, "utf-8"), "s.csv")
    by_side = {r.side: r for r in parsed.rows}
    assert by_side["sell"].quantity == 2300
    assert by_side["buy"].quantity == 3300


def test_same_day_sell_is_ordered_after_buy(db_session):
    """同一天的卖出必须排在买入之后处理，否则会被误判成「无底仓」而跳过。"""
    rows = [
        ["成交日期", "成交时间", "证券代码", "证券名称", "操作", "成交数量", "成交均价", "手续费"],
        # 文件是倒序导出的：先出现下午的卖出，再出现上午的买入
        ["20261208", "14:00:01", "301655", "绿控传动", "证券卖出", "-1000", "18.00", "5.00"],
        ["20261208", "09:35:12", "301655", "绿控传动", "证券买入", "1000", "17.00", "5.00"],
    ]
    parsed = parse_statement(_csv_bytes(rows, "utf-8"), "s.csv")
    assert [r.side for r in parsed.rows] == ["buy", "sell"]  # 已按时间升序

    result = apply_import(parsed.rows, parsed.warnings, parsed.skipped, dry_run=False)
    assert result["summary"]["imported"] == 2

    with db_session() as db:
        pos = db.query(Position).filter(Position.stock_code == "301655").one()
        assert pos.status == "closed"
        assert pos.quantity == 0
        # 1000 股 @18 卖出，成本约 17.005 → 实现约 990
        assert pos.realized_pnl > 900


def test_oversell_closes_position_without_fake_profit(db_session):
    """卖出量大于已知买入量时（含交割单开始前的持仓），清仓但不为未知成本部分造利润。"""
    rows = [
        ["成交日期", "成交时间", "证券代码", "证券名称", "操作", "成交数量", "成交均价", "手续费"],
        ["20240102", "10:00:00", "603496", "恒为科技", "证券买入", "1000", "30.00", "5.00"],
        ["20240103", "10:06:01", "603496", "恒为科技", "证券卖出", "-3000", "29.47", "15.00"],
    ]
    parsed = parse_statement(_csv_bytes(rows, "utf-8"), "s.csv")
    apply_import(parsed.rows, parsed.warnings, parsed.skipped, dry_run=False)

    with db_session() as db:
        pos = db.query(Position).filter(Position.stock_code == "603496").one()
        assert pos.status == "closed"
        assert pos.quantity == 0
        # 只对 1000 股计盈亏：(29.47-30.005)*1000 - 5 ≈ -540，绝不能是 +58000
        assert -700 < pos.realized_pnl < -400


def test_identical_same_time_rows_are_both_imported(db_session):
    """15:00:00 的两笔同价同量卖出是真实的两笔，不能被判重吞掉；重导仍要幂等。"""
    rows = [
        ["成交日期", "成交时间", "证券代码", "证券名称", "操作", "成交数量", "成交均价", "手续费"],
        ["20250416", "13:47:09", "002138", "顺络电子", "证券买入", "2000", "30.00", "10.00"],
        ["20250417", "15:00:00", "002138", "顺络电子", "证券卖出", "-1000", "26.94", "18.47"],
        ["20250417", "15:00:00", "002138", "顺络电子", "证券卖出", "-1000", "26.94", "18.47"],
    ]
    parsed = parse_statement(_csv_bytes(rows, "utf-8"), "s.csv")

    first = apply_import(parsed.rows, parsed.warnings, parsed.skipped, dry_run=False)
    assert first["summary"]["imported"] == 3
    with db_session() as db:
        pos = db.query(Position).filter(Position.stock_code == "002138").one()
        assert pos.status == "closed"
        assert db.query(PositionTrade).count() == 3

    again = apply_import(parsed.rows, parsed.warnings, parsed.skipped, dry_run=False)
    assert again["summary"]["imported"] == 0
    assert again["summary"]["duplicate"] == 3
    with db_session() as db:
        assert db.query(PositionTrade).count() == 3
