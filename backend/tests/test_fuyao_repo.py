"""复要（同花顺数据）HTTP 客户端的单元测试。

跑法：cd /home/ubuntu/quant-agent-lab && python3 -m unittest backend.tests.test_fuyao_repo -v

只测 `app.repo.fuyao`，网络一律 mock，不发真实请求。
"""

from __future__ import annotations

import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

# 与 pytest 不同，`python3 -m unittest` 不会自动把 backend/ 加进 sys.path；
# 这里手动补上，保证与 test_contracts.py 一样能直接 `from app.xxx import ...`。
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.repo import fuyao  # noqa: E402


class _FakeResponse:
    """模拟 urlopen 返回的响应对象：支持 with 语句与 read()。"""

    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    def read(self) -> bytes:
        return self._payload


class FuyaoRequestTests(unittest.TestCase):
    """_request() 的三种走向：正常 / 业务错误 / 网络异常。"""

    def test_request_returns_body_data(self):
        resp = _FakeResponse(b'{"code": 0, "message": "ok", "data": {"x": 1}}')
        with mock.patch.object(fuyao.urllib.request, "urlopen", return_value=resp):
            data = fuyao._request("/api/a-share/prices/snapshot", {"q": "600519"})
        self.assertEqual(data, {"x": 1})

    def test_request_raises_on_business_error(self):
        resp = _FakeResponse(b'{"code": 2004, "message": "no permission", "data": null}')
        with mock.patch.object(fuyao.urllib.request, "urlopen", return_value=resp):
            with self.assertRaises(fuyao.FuyaoError) as ctx:
                fuyao._request("/api/a-share/foo", {})
        self.assertEqual(ctx.exception.code, 2004)

    def test_request_raises_on_network_error(self):
        with mock.patch.object(
            fuyao.urllib.request, "urlopen", side_effect=fuyao.urllib.error.URLError("boom")
        ):
            with self.assertRaises(fuyao.FuyaoError) as ctx:
                fuyao._request("/api/a-share/foo", {})
        self.assertIsNone(ctx.exception.code)


class FuyaoGetTests(unittest.TestCase):
    def test_get_raises_when_no_api_key(self):
        with mock.patch.object(fuyao, "configured", return_value=False):
            with self.assertRaises(fuyao.FuyaoError) as ctx:
                fuyao._get("/api/a-share/foo")
        self.assertIn("未配置", str(ctx.exception))


class FuyaoPublicApiTests(unittest.TestCase):
    """高层接口：mock 掉缓存层，不让请求真正落地。"""

    def test_latest_trade_date_ms(self):
        fake = {"trade_date": "2026-11-13"}
        with mock.patch.object(fuyao, "configured", return_value=True), mock.patch.object(
            fuyao.cache, "memo", return_value=(fake, {})
        ):
            ms = fuyao.latest_trade_date_ms()
        expected = int(
            datetime(2026, 11, 13).replace(tzinfo=timezone(timedelta(hours=8))).timestamp() * 1000
        )
        self.assertEqual(ms, expected)

    def test_latest_trade_date_ms_none_on_error(self):
        with mock.patch.object(
            fuyao, "limit_up_statistics", side_effect=fuyao.FuyaoError("boom")
        ):
            self.assertIsNone(fuyao.latest_trade_date_ms())

    def test_snapshot_prices(self):
        items = [
            {"ticker": "600519", "last_price": 1500.0, "price_change_ratio_pct": 2.0},
            {"ticker": "000858", "last_price": 100.0, "price_change_ratio_pct": None},
            {"ticker": "999999", "last_price": 50.0},  # 未请求
            {"ticker": "600036", "last_price": None},  # 缺价，跳过
        ]
        with mock.patch.object(fuyao, "configured", return_value=True), mock.patch.object(
            fuyao.cache, "memo", return_value=({"item": items}, {})
        ):
            out = fuyao.snapshot_prices(["600519", "000858", "600036"])

        self.assertEqual(set(out), {"600519", "000858"})
        self.assertEqual(out["600519"]["price"], 1500.0)
        self.assertAlmostEqual(out["600519"]["prev_close"], 1500.0 / 1.02, places=6)
        self.assertEqual(out["600519"]["date"], "实时快照")
        self.assertEqual(out["000858"]["prev_close"], 100.0)

    def test_snapshot_prices_empty_codes(self):
        self.assertEqual(fuyao.snapshot_prices([]), {})


if __name__ == "__main__":
    unittest.main()
