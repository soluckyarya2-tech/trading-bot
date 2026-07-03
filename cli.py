#!/usr/bin/env python3
"""
CLI entry point for the Binance Futures Testnet trading bot.

Examples
--------
Market order:
    python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01

Limit order:
    python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000

Stop-limit order (bonus):
    python cli.py --symbol BTCUSDT --side SELL --type STOP_LIMIT --quantity 0.01 \\
        --price 60000 --stop-price 60500

Dry run (no real API keys / no network calls, just to test the plumbing):
    python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 --dry-run
"""

import argparse
import os
import sys

from bot.client import BinanceFuturesClient, DEFAULT_BASE_URL
from bot.logging_config import setup_logger
from bot.orders import OrderExecutionError, OrderManager
from bot.validators import ValidationError, build_order_request

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # python-dotenv is optional; env vars can be set directly


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trading_bot",
        description="Place MARKET / LIMIT / STOP_LIMIT orders on Binance Futures Testnet (USDT-M).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--symbol", required=True, help="Trading pair, e.g. BTCUSDT")
    parser.add_argument("--side", required=True, choices=["BUY", "SELL", "buy", "sell"], help="Order side")
    parser.add_argument(
        "--type",
        dest="order_type",
        required=True,
        choices=["MARKET", "LIMIT", "STOP_LIMIT", "market", "limit", "stop_limit"],
        help="Order type",
    )
    parser.add_argument("--quantity", required=True, help="Order quantity, e.g. 0.01")
    parser.add_argument("--price", default=None, help="Limit price (required for LIMIT / STOP_LIMIT)")
    parser.add_argument("--stop-price", default=None, help="Stop trigger price (required for STOP_LIMIT)")
    parser.add_argument(
        "--time-in-force", default="GTC", choices=["GTC", "IOC", "FOK", "gtc", "ioc", "fok"],
        help="Time in force for LIMIT/STOP_LIMIT orders (default: GTC)",
    )
    parser.add_argument(
        "--base-url", default=DEFAULT_BASE_URL,
        help=f"API base URL (default: {DEFAULT_BASE_URL})",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Simulate the order locally without calling Binance or needing real API keys.",
    )
    return parser


def print_summary(title: str, fields: dict) -> None:
    print(f"\n{title}")
    print("-" * len(title))
    for k, v in fields.items():
        if v is not None:
            print(f"  {k:<12}: {v}")


def main() -> int:
    logger = setup_logger()
    parser = build_arg_parser()
    args = parser.parse_args()

    # --- Validate input ---------------------------------------------------
    try:
        order_request = build_order_request(
            symbol=args.symbol,
            side=args.side,
            order_type=args.order_type,
            quantity=args.quantity,
            price=args.price,
            stop_price=args.stop_price,
            time_in_force=args.time_in_force,
        )
    except ValidationError as exc:
        logger.error("VALIDATION ERROR | %s", exc)
        print(f"\n❌ Invalid input: {exc}")
        return 1

    print_summary(
        "Order Request",
        {
            "Symbol": order_request.symbol,
            "Side": order_request.side,
            "Type": order_request.order_type,
            "Quantity": order_request.quantity,
            "Price": order_request.price,
            "Stop Price": order_request.stop_price,
            "Time in Force": order_request.time_in_force if order_request.order_type != "MARKET" else None,
        },
    )

    # --- Build client -------------------------------------------------
    api_key = os.environ.get("BINANCE_API_KEY", "")
    api_secret = os.environ.get("BINANCE_API_SECRET", "")

    try:
        client = BinanceFuturesClient(
            api_key=api_key,
            api_secret=api_secret,
            base_url=args.base_url,
            dry_run=args.dry_run,
        )
    except ValueError as exc:
        logger.error("CONFIG ERROR | %s", exc)
        print(f"\n❌ Configuration error: {exc}")
        return 1

    # --- Place order ----------------------------------------------------
    manager = OrderManager(client)
    try:
        response = manager.place_order(order_request)
    except OrderExecutionError as exc:
        print(f"\n❌ Order failed: {exc}")
        return 1
    except Exception as exc:  # noqa: BLE001 - final safety net, still logged
        logger.exception("UNEXPECTED ERROR placing order")
        print(f"\n❌ Unexpected error: {exc}")
        return 1

    print_summary(
        "Order Response",
        {
            "Order ID": response.get("orderId"),
            "Status": response.get("status"),
            "Executed Qty": response.get("executedQty"),
            "Avg Price": response.get("avgPrice"),
            "Note": response.get("note"),
        },
    )
    print("\n✅ Order placed successfully.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
