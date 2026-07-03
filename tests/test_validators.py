"""Unit tests for bot/validators.py — no network, no credentials needed."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bot.validators import ValidationError, build_order_request


def test_valid_market_order():
    req = build_order_request("btcusdt", "buy", "market", "0.01")
    assert req.symbol == "BTCUSDT"
    assert req.side == "BUY"
    assert req.order_type == "MARKET"
    assert req.quantity == 0.01
    assert req.price is None


def test_valid_limit_order():
    req = build_order_request("BTCUSDT", "SELL", "LIMIT", "0.02", price="65000")
    assert req.order_type == "LIMIT"
    assert req.price == 65000.0


def test_valid_stop_limit_order():
    req = build_order_request(
        "ETHUSDT", "SELL", "STOP_LIMIT", "0.5", price="3000", stop_price="3050"
    )
    assert req.price == 3000.0
    assert req.stop_price == 3050.0


def test_limit_order_missing_price_raises():
    with pytest.raises(ValidationError, match="price is required"):
        build_order_request("BTCUSDT", "BUY", "LIMIT", "0.01")


def test_stop_limit_missing_stop_price_raises():
    with pytest.raises(ValidationError, match="stop_price is required"):
        build_order_request("BTCUSDT", "BUY", "STOP_LIMIT", "0.01", price="60000")


@pytest.mark.parametrize("bad_symbol", ["", "BTC", "BTC-USDT", "12345"])
def test_invalid_symbol_raises(bad_symbol):
    with pytest.raises(ValidationError):
        build_order_request(bad_symbol, "BUY", "MARKET", "0.01")


def test_invalid_side_raises():
    with pytest.raises(ValidationError, match="Invalid side"):
        build_order_request("BTCUSDT", "HOLD", "MARKET", "0.01")


def test_invalid_order_type_raises():
    with pytest.raises(ValidationError, match="Invalid order type"):
        build_order_request("BTCUSDT", "BUY", "TWAP", "0.01")


@pytest.mark.parametrize("bad_qty", ["0", "-1", "abc", ""])
def test_invalid_quantity_raises(bad_qty):
    with pytest.raises(ValidationError):
        build_order_request("BTCUSDT", "BUY", "MARKET", bad_qty)


def test_negative_price_raises():
    with pytest.raises(ValidationError, match="greater than 0"):
        build_order_request("BTCUSDT", "BUY", "LIMIT", "0.01", price="-100")


def test_invalid_time_in_force_raises():
    with pytest.raises(ValidationError, match="Invalid time_in_force"):
        build_order_request("BTCUSDT", "BUY", "LIMIT", "0.01", price="100", time_in_force="XYZ")
