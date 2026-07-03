"""
Order placement logic — sits between the CLI and the API client.

Responsible for turning a validated OrderRequest into a client call,
logging the request/response/outcome, and normalizing errors so the
CLI layer only has to deal with one exception type.

MARKET orders are expected to fill immediately, but Binance's initial
POST /fapi/v1/order response can sometimes still show status=NEW /
executedQty=0 before the match engine catches up. To make sure the CLI
output and logs reflect the true outcome (FILLED, executedQty, avgPrice)
rather than a transient "just accepted" state, we briefly poll
GET /fapi/v1/order after a MARKET order if the initial response isn't
already FILLED.
"""

import time
from typing import Any, Dict, Optional

from .client import BinanceAPIError, BinanceFuturesClient, BinanceNetworkError
from .logging_config import get_logger
from .validators import OrderRequest

logger = get_logger()

# How many times / how often to re-check a MARKET order's status if the
# initial response hasn't shown FILLED yet.
MARKET_FILL_POLL_ATTEMPTS = 3
MARKET_FILL_POLL_DELAY_S = 0.5


class OrderExecutionError(Exception):
    """Raised when an order could not be placed, wrapping the root cause."""


class OrderManager:
    def __init__(self, client: BinanceFuturesClient):
        self.client = client

    def place_order(self, request: OrderRequest) -> Dict[str, Any]:
        logger.info(
            "ORDER REQUEST | symbol=%s side=%s type=%s qty=%s price=%s stop_price=%s tif=%s",
            request.symbol,
            request.side,
            request.order_type,
            request.quantity,
            request.price,
            request.stop_price,
            request.time_in_force,
        )
        try:
            response = self.client.place_order(
                symbol=request.symbol,
                side=request.side,
                order_type=request.order_type,
                quantity=request.quantity,
                price=request.price,
                stop_price=request.stop_price,
                time_in_force=request.time_in_force,
            )
        except BinanceAPIError as exc:
            logger.error("ORDER FAILED (API error) | %s | payload=%s", exc, exc.payload)
            raise OrderExecutionError(f"Binance rejected the order: {exc}") from exc
        except BinanceNetworkError as exc:
            logger.error("ORDER FAILED (network error) | %s", exc)
            raise OrderExecutionError(f"Could not reach Binance: {exc}") from exc

        if request.order_type == "MARKET" and response.get("status") != "FILLED":
            response = self._poll_for_fill(
                symbol=request.symbol,
                order_id=response.get("orderId"),
                fallback_response=response,
            )

        logger.info(
            "ORDER RESPONSE | orderId=%s status=%s executedQty=%s avgPrice=%s",
            response.get("orderId"),
            response.get("status"),
            response.get("executedQty"),
            response.get("avgPrice"),
        )
        return response

    def _poll_for_fill(
        self, symbol: str, order_id: Optional[int], fallback_response: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Re-check a MARKET order's status a few times until it shows FILLED
        (or we give up and return the last known state)."""
        if order_id is None:
            return fallback_response

        latest = fallback_response
        for attempt in range(1, MARKET_FILL_POLL_ATTEMPTS + 1):
            time.sleep(MARKET_FILL_POLL_DELAY_S)
            try:
                latest = self.client.get_order(symbol, order_id)
            except (BinanceAPIError, BinanceNetworkError) as exc:
                logger.warning(
                    "POLL FAILED | orderId=%s attempt=%s | %s — using last known state",
                    order_id, attempt, exc,
                )
                break

            logger.debug(
                "POLL | orderId=%s attempt=%s status=%s executedQty=%s",
                order_id, attempt, latest.get("status"), latest.get("executedQty"),
            )
            if latest.get("status") == "FILLED":
                return latest

        logger.warning(
            "Order %s did not reach FILLED status after %s polling attempt(s); "
            "reporting last known state (%s).",
            order_id, MARKET_FILL_POLL_ATTEMPTS, latest.get("status"),
        )
        return latest
