"""
Input validation for order requests.

Keeping validation separate from CLI parsing and from the API client
means the same rules can be unit-tested in isolation and reused if a
different front-end (web UI, scheduler, etc.) is added later.
"""

from dataclasses import dataclass
from typing import Optional

VALID_SIDES = {"BUY", "SELL"}
VALID_ORDER_TYPES = {"MARKET", "LIMIT", "STOP_LIMIT"}
VALID_TIME_IN_FORCE = {"GTC", "IOC", "FOK"}


class ValidationError(ValueError):
    """Raised when user-supplied order input fails validation."""


@dataclass
class OrderRequest:
    symbol: str
    side: str
    order_type: str
    quantity: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    time_in_force: str = "GTC"


def validate_symbol(symbol: str) -> str:
    if not symbol or not isinstance(symbol, str):
        raise ValidationError("Symbol is required (e.g. BTCUSDT).")
    symbol = symbol.strip().upper()
    if not symbol.isalnum():
        raise ValidationError(f"Symbol '{symbol}' looks malformed — use e.g. BTCUSDT.")
    if len(symbol) < 5:
        raise ValidationError(f"Symbol '{symbol}' is too short to be a valid trading pair.")
    if symbol.isdigit():
        raise ValidationError(f"Symbol '{symbol}' must contain letters, e.g. BTCUSDT.")
    return symbol


def validate_side(side: str) -> str:
    if not side:
        raise ValidationError("Side is required (BUY or SELL).")
    side = side.strip().upper()
    if side not in VALID_SIDES:
        raise ValidationError(f"Invalid side '{side}'. Must be one of {sorted(VALID_SIDES)}.")
    return side


def validate_order_type(order_type: str) -> str:
    if not order_type:
        raise ValidationError("Order type is required (MARKET, LIMIT, or STOP_LIMIT).")
    order_type = order_type.strip().upper()
    if order_type not in VALID_ORDER_TYPES:
        raise ValidationError(
            f"Invalid order type '{order_type}'. Must be one of {sorted(VALID_ORDER_TYPES)}."
        )
    return order_type


def validate_quantity(quantity) -> float:
    try:
        quantity = float(quantity)
    except (TypeError, ValueError):
        raise ValidationError(f"Quantity must be a number, got '{quantity}'.")
    if quantity <= 0:
        raise ValidationError("Quantity must be greater than 0.")
    return quantity


def validate_price(price, *, required: bool, field_name: str = "price") -> Optional[float]:
    if price is None or price == "":
        if required:
            raise ValidationError(f"{field_name} is required for this order type.")
        return None
    try:
        price = float(price)
    except (TypeError, ValueError):
        raise ValidationError(f"{field_name} must be a number, got '{price}'.")
    if price <= 0:
        raise ValidationError(f"{field_name} must be greater than 0.")
    return price


def validate_time_in_force(tif: str) -> str:
    tif = (tif or "GTC").strip().upper()
    if tif not in VALID_TIME_IN_FORCE:
        raise ValidationError(f"Invalid time_in_force '{tif}'. Must be one of {sorted(VALID_TIME_IN_FORCE)}.")
    return tif


def build_order_request(
    symbol: str,
    side: str,
    order_type: str,
    quantity,
    price=None,
    stop_price=None,
    time_in_force: str = "GTC",
) -> OrderRequest:
    """Validate all raw CLI input and return a clean OrderRequest, or raise ValidationError."""
    symbol = validate_symbol(symbol)
    side = validate_side(side)
    order_type = validate_order_type(order_type)
    quantity = validate_quantity(quantity)
    tif = validate_time_in_force(time_in_force)

    price = validate_price(price, required=(order_type in {"LIMIT", "STOP_LIMIT"}), field_name="price")
    stop_price = validate_price(
        stop_price, required=(order_type == "STOP_LIMIT"), field_name="stop_price"
    )

    return OrderRequest(
        symbol=symbol,
        side=side,
        order_type=order_type,
        quantity=quantity,
        price=price,
        stop_price=stop_price,
        time_in_force=tif,
    )
