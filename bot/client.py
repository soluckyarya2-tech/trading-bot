"""
Thin wrapper around the Binance Futures (USDT-M) Testnet REST API.

Implemented with plain `requests` + HMAC-SHA256 signing rather than the
python-binance SDK, so the signing/request logic is fully visible and
easy to reason about / extend (e.g. for STOP_LIMIT or other endpoints).

Docs: https://developers.binance.com/docs/derivatives/usds-margined-futures/general-info
REST base URL (testnet): https://demo-fapi.binance.com
Key generation: log into https://testnet.binancefuture.com with GitHub,
then generate an API key from the dashboard (separate system from a
real Binance account — no KYC/PAN required).
"""

import hashlib
import hmac
import time
from typing import Any, Dict, Optional
from urllib.parse import urlencode

import requests

from .logging_config import get_logger

logger = get_logger()

DEFAULT_BASE_URL = "https://demo-fapi.binance.com"
RECV_WINDOW_MS = 5000
REQUEST_TIMEOUT_S = 10


class BinanceAPIError(Exception):
    """Raised when Binance returns a non-2xx / error-coded response."""

    def __init__(self, message: str, status_code: Optional[int] = None, payload: Optional[dict] = None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload or {}


class BinanceNetworkError(Exception):
    """Raised for connection/timeout failures talking to Binance."""


class BinanceFuturesClient:
    """Signed REST client for Binance USDT-M Futures Testnet."""

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        base_url: str = DEFAULT_BASE_URL,
        dry_run: bool = False,
    ):
        if not dry_run and (not api_key or not api_secret):
            raise ValueError(
                "API key and secret are required (set BINANCE_API_KEY / BINANCE_API_SECRET, "
                "or pass --dry-run to test without real credentials)."
            )
        self.api_key = api_key
        self.api_secret = api_secret
        self.base_url = base_url.rstrip("/")
        self.dry_run = dry_run
        self.session = requests.Session()
        self.session.headers.update({"X-MBX-APIKEY": api_key or ""})

    # -- internals -----------------------------------------------------

    def _sign(self, params: Dict[str, Any]) -> str:
        query = urlencode(params, doseq=True)
        return hmac.new(self.api_secret.encode(), query.encode(), hashlib.sha256).hexdigest()

    def _signed_request(self, method: str, path: str, params: Dict[str, Any]) -> Dict[str, Any]:
        params = {k: v for k, v in params.items() if v is not None}
        params["timestamp"] = int(time.time() * 1000)
        params["recvWindow"] = RECV_WINDOW_MS
        params["signature"] = self._sign(params)

        url = f"{self.base_url}{path}"
        logger.debug("REQUEST %s %s params=%s", method, url, {**params, "signature": "***"})

        if self.dry_run:
            logger.info("[DRY-RUN] Skipping real network call to %s", url)
            return self._simulate_response(params)

        try:
            resp = self.session.request(method, url, params=params, timeout=REQUEST_TIMEOUT_S)
        except requests.exceptions.RequestException as exc:
            logger.error("NETWORK ERROR calling %s %s: %s", method, url, exc)
            raise BinanceNetworkError(f"Network error calling Binance: {exc}") from exc

        logger.debug("RESPONSE status=%s body=%s", resp.status_code, resp.text)

        try:
            data = resp.json()
        except ValueError:
            data = {"raw": resp.text}

        if not resp.ok:
            err_msg = data.get("msg", str(data)) if isinstance(data, dict) else str(data)
            logger.error("API ERROR status=%s msg=%s", resp.status_code, err_msg)
            raise BinanceAPIError(err_msg, status_code=resp.status_code, payload=data)

        return data

    @staticmethod
    def _simulate_response(params: Dict[str, Any]) -> Dict[str, Any]:
        """Produce a realistic-looking order response for --dry-run mode."""
        price = params.get("price") or params.get("stopPrice") or "0"
        return {
            "orderId": int(time.time() * 1000) % 10_000_000,
            "symbol": params.get("symbol"),
            "status": "FILLED" if params.get("type") == "MARKET" else "NEW",
            "side": params.get("side"),
            "type": params.get("type"),
            "origQty": params.get("quantity"),
            "executedQty": params.get("quantity") if params.get("type") == "MARKET" else "0",
            "avgPrice": price if params.get("type") == "MARKET" else "0",
            "price": params.get("price", "0"),
            "timeInForce": params.get("timeInForce", "GTC"),
            "note": "SIMULATED (--dry-run mode, no real order was placed)",
        }

    # -- public endpoints ------------------------------------------------

    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        time_in_force: str = "GTC",
    ) -> Dict[str, Any]:
        """POST /fapi/v1/order — place a MARKET, LIMIT, or STOP_LIMIT order (STOP variant)."""
        params: Dict[str, Any] = {
            "symbol": symbol,
            "side": side,
            "type": "STOP" if order_type == "STOP_LIMIT" else order_type,
            "quantity": quantity,
        }
        if order_type == "LIMIT":
            params["price"] = price
            params["timeInForce"] = time_in_force
        elif order_type == "STOP_LIMIT":
            params["price"] = price
            params["stopPrice"] = stop_price
            params["timeInForce"] = time_in_force
        # MARKET orders need neither price nor timeInForce

        return self._signed_request("POST", "/fapi/v1/order", params)

    def get_order(self, symbol: str, order_id: int) -> Dict[str, Any]:
        """GET /fapi/v1/order — check status of a previously placed order."""
        return self._signed_request("GET", "/fapi/v1/order", {"symbol": symbol, "orderId": order_id})

    def account_balance(self) -> Any:
        """GET /fapi/v2/balance — useful sanity check that credentials work."""
        return self._signed_request("GET", "/fapi/v2/balance", {})
