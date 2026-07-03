"""
Unit tests for bot/client.py.

Network calls are mocked (via monkeypatching requests.Session.request) so
these run offline and don't need real API keys — separate from the
--dry-run mode, which is for manual/CLI testing rather than automated tests.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.client import BinanceAPIError, BinanceFuturesClient, BinanceNetworkError


class FakeResponse:
    def __init__(self, status_code, json_data):
        self.status_code = status_code
        self._json = json_data
        self.text = str(json_data)
        self.ok = 200 <= status_code < 300

    def json(self):
        return self._json


def test_dry_run_does_not_call_network(monkeypatch):
    def fail_if_called(*args, **kwargs):
        raise AssertionError("Network should not be called in dry-run mode")

    monkeypatch.setattr("requests.Session.request", fail_if_called)

    client = BinanceFuturesClient(api_key="", api_secret="", dry_run=True)
    response = client.place_order("BTCUSDT", "BUY", "MARKET", 0.01)
    assert response["symbol"] == "BTCUSDT"
    assert response["status"] == "FILLED"


def test_successful_order_returns_parsed_json(monkeypatch):
    fake_payload = {
        "orderId": 123456,
        "symbol": "BTCUSDT",
        "status": "NEW",
        "executedQty": "0",
        "avgPrice": "0",
    }

    def fake_request(self, method, url, params=None, timeout=None):
        assert method == "POST"
        assert "signature" in params
        return FakeResponse(200, fake_payload)

    monkeypatch.setattr("requests.Session.request", fake_request)

    client = BinanceFuturesClient(api_key="key", api_secret="secret")
    response = client.place_order("BTCUSDT", "SELL", "LIMIT", 0.01, price=65000, time_in_force="GTC")
    assert response == fake_payload


def test_api_error_raises_binance_api_error(monkeypatch):
    def fake_request(self, method, url, params=None, timeout=None):
        return FakeResponse(400, {"code": -1121, "msg": "Invalid symbol."})

    monkeypatch.setattr("requests.Session.request", fake_request)

    client = BinanceFuturesClient(api_key="key", api_secret="secret")
    with pytest.raises(BinanceAPIError, match="Invalid symbol"):
        client.place_order("NOTREAL", "BUY", "MARKET", 0.01)


def test_network_failure_raises_binance_network_error(monkeypatch):
    import requests

    def fake_request(self, method, url, params=None, timeout=None):
        raise requests.exceptions.ConnectionError("connection refused")

    monkeypatch.setattr("requests.Session.request", fake_request)

    client = BinanceFuturesClient(api_key="key", api_secret="secret")
    with pytest.raises(BinanceNetworkError):
        client.place_order("BTCUSDT", "BUY", "MARKET", 0.01)


def test_missing_credentials_raises_value_error():
    with pytest.raises(ValueError, match="API key and secret are required"):
        BinanceFuturesClient(api_key="", api_secret="", dry_run=False)
