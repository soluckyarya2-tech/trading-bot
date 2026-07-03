"""Unit tests for bot/orders.py — MARKET order fill-status polling."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.orders import OrderManager, OrderExecutionError
from bot.validators import build_order_request


class FakeClient:
    """Stand-in for BinanceFuturesClient with scripted responses."""

    def __init__(self, place_order_response, get_order_responses=None):
        self._place_order_response = place_order_response
        self._get_order_responses = list(get_order_responses or [])
        self.get_order_calls = 0

    def place_order(self, **kwargs):
        return self._place_order_response

    def get_order(self, symbol, order_id):
        self.get_order_calls += 1
        return self._get_order_responses.pop(0)


def test_market_order_already_filled_skips_polling(monkeypatch):
    client = FakeClient({"orderId": 1, "status": "FILLED", "executedQty": "0.01", "avgPrice": "65000"})
    manager = OrderManager(client)
    request = build_order_request("BTCUSDT", "BUY", "MARKET", "0.01")

    response = manager.place_order(request)

    assert response["status"] == "FILLED"
    assert client.get_order_calls == 0


def test_market_order_polls_until_filled(monkeypatch):
    monkeypatch.setattr("bot.orders.time.sleep", lambda s: None)  # skip real delay in tests

    client = FakeClient(
        place_order_response={"orderId": 42, "status": "NEW", "executedQty": "0", "avgPrice": "0"},
        get_order_responses=[
            {"orderId": 42, "status": "NEW", "executedQty": "0", "avgPrice": "0"},
            {"orderId": 42, "status": "FILLED", "executedQty": "0.01", "avgPrice": "65123.4"},
        ],
    )
    manager = OrderManager(client)
    request = build_order_request("BTCUSDT", "BUY", "MARKET", "0.01")

    response = manager.place_order(request)

    assert response["status"] == "FILLED"
    assert response["avgPrice"] == "65123.4"
    assert client.get_order_calls == 2


def test_market_order_gives_up_after_max_attempts(monkeypatch):
    monkeypatch.setattr("bot.orders.time.sleep", lambda s: None)

    still_new = {"orderId": 7, "status": "NEW", "executedQty": "0", "avgPrice": "0"}
    client = FakeClient(
        place_order_response=still_new,
        get_order_responses=[still_new, still_new, still_new],
    )
    manager = OrderManager(client)
    request = build_order_request("BTCUSDT", "BUY", "MARKET", "0.01")

    response = manager.place_order(request)

    # Never reached FILLED — should return last known state, not raise.
    assert response["status"] == "NEW"
    assert client.get_order_calls == 3


def test_limit_order_never_polls(monkeypatch):
    client = FakeClient({"orderId": 5, "status": "NEW", "executedQty": "0", "avgPrice": "0"})
    manager = OrderManager(client)
    request = build_order_request("BTCUSDT", "SELL", "LIMIT", "0.01", price="65000")

    response = manager.place_order(request)

    assert response["status"] == "NEW"
    assert client.get_order_calls == 0
