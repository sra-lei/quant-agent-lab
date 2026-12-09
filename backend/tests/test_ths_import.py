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
