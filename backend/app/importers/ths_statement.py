"""同花顺交割单导入。

交割单（对账单）来自券商导出或同花顺「交割单」页，列名各家略有差异，
所以这里按**别名匹配 + 容错解析**处理，而不是写死列序：

* 表头前常有标题行/账户信息行，先扫前 15 行找表头
* 编码可能是 utf-8-sig / gb18030（Windows 导出居多）
* 分隔符可能是逗号或制表符
* 只导入「买入 / 卖出」；申购、红利、利息、转托管等记为跳过并说明原因

导入不直接改持仓字段：只写 `position_trades` 流水，再按流水重算
（`repo.positions.recalc`），保证与手工录入走同一套成本口径。
"""

from __future__ import annotations

import csv
import io
import re
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

# 列名别名（已做去空格/括号归一）
_ALIASES: dict[str, tuple[str, ...]] = {
    "date": ("成交日期", "发生日期", "交易日期", "日期"),
    "time": ("成交时间", "委托时间", "时间"),
    "code": ("证券代码", "股票代码", "代码", "证券编号"),
    "name": ("证券名称", "股票名称", "名称", "证券简称"),
    "side": ("操作", "买卖标志", "业务名称", "摘要", "委托方向", "买卖方向", "成交类型"),
    "qty": ("成交数量", "发生数量", "成交量", "数量", "成交股数"),
    "price": ("成交均价", "成交价格", "成交价", "价格", "成交单价"),
    "amount": ("成交金额", "发生金额", "金额", "成交额"),
}

# 费用类列：佣金与「手续费」只取其一，避免重复计算
_FEE_COLS = ("佣金", "手续费", "交易手续费", "佣金费用", "净佣金")
_TAX_COLS = ("印花税",)
_OTHER_FEE_COLS = ("过户费", "规费", "其他费用", "交易费用", "附加费", "结算费")

MAX_FILE_BYTES = 5 * 1024 * 1024


class StatementError(ValueError):
    """交割单无法解析（列缺失/编码错误等），由 API 转成 400。"""


@dataclass
class ParsedRow:
    trade_date: str
    trade_time: str
    stock_code: str
    stock_name: str
    side: str
    quantity: int
    price: float
    fee: float
    amount: float
    note: str = ""


@dataclass
class ParseResult:
    rows: list[ParsedRow] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    skipped: list[dict[str, Any]] = field(default_factory=list)
    columns: dict[str, str] = field(default_factory=dict)


def _norm(name: Any) -> str:
    return re.sub(r"[\s（）()\u3000]", "", str(name or ""))


def _num(value: Any) -> float | None:
    """把 "1,234.50 元" / 空串 / "-" 解析成 float。"""
    if value is None:
        return None
    text = str(value).replace(",", "").replace("，", "").replace("元", "").strip()
    if text in {"", "-", "--", "—", "nan", "None"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _norm_time(value: Any) -> str:
    """把 09:55:58 / 095558 / 9:5:8 统一成 HH:MM:SS，缺失给 00:00:00。"""
    text = str(value or "").strip()
    m = re.match(r"^(\d{1,2}):?(\d{2}):?(\d{2})$", text)
    if not m:
        return "00:00:00"
    h, mi, sec = (int(x) for x in m.groups())
    if h > 23 or mi > 59 or sec > 59:
        return "00:00:00"
    return f"{h:02d}:{mi:02d}:{sec:02d}"


def _norm_date(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    m = re.match(r"(\d{4})[-/年]?(\d{2})[-/月]?(\d{2})", text)
    if m:
        y, mo, d = m.groups()
        try:
            return date(int(y), int(mo), int(d)).isoformat()
        except ValueError:
            return None
    return None


def _looks_binary(content: bytes) -> bool:
    """有大量控制字符就当二进制；纯文本（含 GBK）不算。"""
    sample = content[:4096]
    if not sample:
        return False
    control = sum(1 for b in sample if b < 9 or (13 < b < 32))
    return control / len(sample) > 0.05


def _rows_from_file(content: bytes, filename: str) -> list[list[str]]:
    """读成二维字符串数组。

    CSV 用 csv.reader 而不是 pandas：交割单常见的「标题行 2 列 + 明细 10 列」
    会让 pandas 直接抛 ParserError，而 csv.reader 天然容忍不等长的行。
    """
    # 按文件头判断真实类型：券商导出的 .xls 经常实际是 GBK 制表符文本，
    # 只看扩展名会把它丢给 xlrd，然后报「Excel 文件格式不对」
    head = content[:8]
    suffix = Path(filename).suffix.lower()
    is_xlsx = head.startswith(b"PK\x03\x04")
    is_xls = head.startswith(b"\xd0\xcf\x11\xe0")
    if is_xlsx or is_xls or (suffix in {".xlsx", ".xls"} and _looks_binary(content)):
        engine = "openpyxl" if (is_xlsx or suffix == ".xlsx") else "xlrd"
        try:
            frame = pd.read_excel(io.BytesIO(content), header=None, dtype=str, engine=engine)
        except Exception as exc:  # noqa: BLE001
            raise StatementError(f"Excel 解析失败：{exc}") from exc
        return [[("" if pd.isna(c) else str(c)) for c in row] for row in frame.values.tolist()]

    text: str | None = None
    for enc in ("utf-8-sig", "gb18030", "utf-16", "latin1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise StatementError("无法识别文件编码，请另存为 UTF-8 或 GBK 的 CSV")

    sep = "\t" if text.count("\t") > text.count(",") else ","
    rows: list[list[str]] = []
    for row in csv.reader(io.StringIO(text), delimiter=sep):
        if any(str(c).strip() for c in row):
            rows.append([str(c).strip() for c in row])
    if not rows:
        raise StatementError("文件是空的")
    return rows


def _locate_header(rows: list[list[str]]) -> int:
    for i, row in enumerate(rows[:15]):
        cells = [_norm(x) for x in row]
        joined = "|".join(cells)
        has_code = any(k in joined for k in ("证券代码", "股票代码", "代码"))
        has_money = any(k in joined for k in ("成交数量", "数量", "成交金额"))
        if has_code and has_money:
            return i
    raise StatementError(
        "没找到表头行：需要包含「证券代码 / 成交数量」等列，请确认导出的是交割单"
    )


def _column_index(header: list[str]) -> dict[str, int]:
    normalized = {_norm(c): i for i, c in enumerate(header) if str(c).strip()}
    mapping: dict[str, int] = {}
    for key, aliases in _ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[key] = normalized[alias]
                break
    missing = [k for k in ("date", "code", "side", "qty") if k not in mapping]
    if missing:
        names = {"date": "成交日期", "code": "证券代码", "side": "买卖操作", "qty": "成交数量"}
        raise StatementError("缺少必需列：" + "、".join(names[m] for m in missing))
    return mapping


def _cell(row: list[str], idx: int | None) -> str:
    if idx is None or idx >= len(row):
        return ""
    return str(row[idx]).strip()


def _fee_columns(normalized: dict[str, str]) -> list[str]:
    cols: list[str] = []
    # 佣金与手续费互斥：有佣金就只算佣金，避免把「手续费(含佣金)」再加一遍
    if any(c in normalized for c in ("佣金", "净佣金", "佣金费用")):
        cols += [normalized[c] for c in ("佣金", "净佣金", "佣金费用") if c in normalized]
    elif "手续费" in normalized or "交易手续费" in normalized:
        cols += [normalized[c] for c in ("手续费", "交易手续费") if c in normalized]
    for c in _TAX_COLS + _OTHER_FEE_COLS:
        if c in normalized:
            cols.append(normalized[c])
    return cols


def parse_statement(content: bytes, filename: str) -> ParseResult:
    if len(content) > MAX_FILE_BYTES:
        raise StatementError(f"文件超过 {MAX_FILE_BYTES // 1024 // 1024}MB，请拆分后再导入")

    rows = _rows_from_file(content, filename)
    header_idx = _locate_header(rows)
    header = rows[header_idx]
    cols = _column_index(header)

    normalized = {_norm(c): c for c in header if str(c).strip()}
    fee_headers = _fee_columns(normalized)
    fee_idxs = [i for i, c in enumerate(header) if str(c).strip() in fee_headers]

    result = ParseResult(columns={k: header[v] for k, v in cols.items() if v < len(header)})
    for offset, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
        code_text = _cell(row, cols["code"])
        code = re.sub(r"\D", "", code_text)[:6]
        side_text = _cell(row, cols["side"])

        if "买" in side_text:
            side = "buy"
        elif "卖" in side_text:
            side = "sell"
        else:
            if code_text or side_text:
                result.skipped.append(
                    {"row": offset, "code": code_text, "reason": f"非买卖业务（{side_text or '空'}）"}
                )
            continue

        if len(code) != 6:
            result.skipped.append({"row": offset, "code": code_text, "reason": "证券代码无效"})
            continue

        trade_date = _norm_date(_cell(row, cols["date"]))
        if not trade_date:
            result.skipped.append({"row": offset, "code": code, "reason": "成交日期无法识别"})
            continue

        quantity = _num(_cell(row, cols["qty"]))
        if quantity is not None:
            quantity = abs(quantity)
        price = _num(_cell(row, cols.get("price")))
        amount = _num(_cell(row, cols.get("amount")))
        if price is None and amount and quantity:
            price = amount / quantity
        if not quantity or quantity <= 0 or not price or price <= 0:
            result.skipped.append({"row": offset, "code": code, "reason": "数量或价格缺失"})
            continue

        fee = sum(_num(_cell(row, i)) or 0.0 for i in fee_idxs)
        name = _cell(row, cols.get("name"))

        result.rows.append(
            ParsedRow(
                trade_date=trade_date,
                trade_time=_norm_time(_cell(row, cols.get("time"))),
                stock_code=code,
                stock_name=name,
                side=side,
                quantity=int(round(quantity)),
                price=round(price, 3),
                fee=round(fee, 2),
                amount=round(amount if amount is not None else price * quantity, 2),
                note="交割单导入",
            )
        )

    # 必须按「日期 + 时间」升序：同一交易日里先卖后买会导致卖出被当成无底仓而跳过
    result.rows.sort(key=lambda r: (r.trade_date, r.trade_time))
    if not result.rows:
        raise StatementError("没有解析到任何买卖记录，请确认导出的是交割单而不是持仓表")
    return result


def dedupe_key(row: ParsedRow) -> str:
    return (
        f"{row.stock_code}|{row.side}|{row.trade_date}|{row.trade_time}"
        f"|{row.quantity}|{row.price:.3f}|{row.fee:.2f}"
    )


def new_trade_id() -> str:
    return f"trd_{uuid.uuid4().hex[:10]}"


def new_position_id() -> str:
    return f"pos_{uuid.uuid4().hex[:10]}"
