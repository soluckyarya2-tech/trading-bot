# Binance Futures Testnet Trading Bot

A small, structured Python CLI application for placing MARKET, LIMIT, and
STOP_LIMIT orders on **Binance Futures Testnet (USDT-M)**, with logging and
input/error handling built in.

```
trading_bot/
  bot/
    __init__.py
    client.py         # Signed REST client for the Binance Futures Testnet API
    orders.py          # Order placement logic (client-facing, logs outcomes)
    validators.py       # CLI input validation (symbol/side/type/qty/price)
    logging_config.py   # Rotating file + console logging setup
  cli.py               # argparse-based CLI entry point
  logs/
    trading_bot.log     # Sample log output (see "Sample logs" below)
  README.md
  requirements.txt
  .env.example
```

## Setup

1. **Clone / unzip this repo** and `cd trading_bot`.

2. **Create a virtual environment and install dependencies:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Get Binance Futures Testnet API credentials** — this is a fully
   separate sandbox system from a real Binance account, so **no Binance
   account, KYC, or PAN card is needed**:
   - Go to https://testnet.binancefuture.com
   - Click **Log In with GitHub** (if you don't have a GitHub account,
     creating one takes a minute and needs nothing more than an email).
   - Once logged in, scroll to the **API Key** section on the dashboard
     and generate a key + secret. The secret is shown once — copy it
     immediately.
   - The testnet auto-allocates virtual USDT to your futures wallet; if
     you run out, there's a "Get Test Funds" / faucet option on the same
     page.
   - **Note:** the *website* you log into to generate keys is still
     `testnet.binancefuture.com`, but Binance recently moved the
     programmatic REST API to a new base URL,
     `https://demo-fapi.binance.com` — this project already points there
     by default (see `bot/client.py`).

4. **Configure credentials:**
   ```bash
   cp .env.example .env
   # then edit .env and paste your key/secret
   ```

## How to run

### Market order
```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01
```

### Limit order
```bash
python cli.py --symbol BTCUSDT --side SELL --type LIMIT --quantity 0.01 --price 65000
```

### Stop-limit order (bonus feature)
```bash
python cli.py --symbol ETHUSDT --side SELL --type STOP_LIMIT \
  --quantity 0.5 --price 3000 --stop-price 3050
```

### Dry-run mode (no API keys / no network needed)
Useful for verifying the CLI, validation, and logging pipeline without
touching the real testnet API:
```bash
python cli.py --symbol BTCUSDT --side BUY --type MARKET --quantity 0.01 --dry-run
```
In dry-run mode, `client.py` short-circuits before the network call and
returns a realistic simulated response, which still flows through the same
logging and CLI output path as a real order.

### All CLI options
```
--symbol         Trading pair, e.g. BTCUSDT           (required)
--side           BUY or SELL                          (required)
--type           MARKET, LIMIT, or STOP_LIMIT          (required)
--quantity       Order quantity, e.g. 0.01             (required)
--price          Limit price                           (required for LIMIT/STOP_LIMIT)
--stop-price     Stop trigger price                    (required for STOP_LIMIT)
--time-in-force  GTC / IOC / FOK (default: GTC)        (LIMIT/STOP_LIMIT only)
--base-url       Override API base URL                 (default: testnet)
--dry-run        Simulate locally, skip the real API call
```

## Output

Every run prints an **order request summary**, then an **order response
summary** (orderId, status, executedQty, avgPrice), then a clear
success/failure line. Example:

```
Order Request
-------------
  Symbol      : BTCUSDT
  Side        : BUY
  Type        : MARKET
  Quantity    : 0.01

Order Response
--------------
  Order ID    : 6913285
  Status      : FILLED
  Executed Qty: 0.01
  Avg Price   : 43125.10

✅ Order placed successfully.
```

On failure (bad input, rejected order, or network issue), a `❌` message is
printed and the process exits with a non-zero status code; the full detail
is always written to `logs/trading_bot.log`.

## Running the automated tests

Unit tests cover validation logic and the client's request/response/error
handling (network calls are mocked, so no API keys or internet access are
needed):

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -v
```

22 tests, covering: valid MARKET/LIMIT/STOP_LIMIT orders, missing price/stop
price, invalid symbol/side/type/quantity/price/time-in-force, dry-run
short-circuiting the network layer, successful order parsing, API error
handling (`BinanceAPIError`), and network failure handling
(`BinanceNetworkError`).

## Logging

All requests, responses, and errors are logged to `logs/trading_bot.log`
(rotating, 1MB x 5 backups) at DEBUG level, while the console only shows
INFO+ for readability. Each order logs:
- the outgoing request parameters (signature redacted)
- the raw response status/body
- a structured one-line request/response summary for quick grepping
- full stack traces for unexpected errors, and clear messages for
  validation / API / network errors specifically

### Sample logs
`logs/trading_bot.log` in this repo already contains sample entries from
one MARKET order, one LIMIT order, and one STOP_LIMIT order, generated with
`--dry-run` (since this environment has no outbound access to Binance's
domain). The request/response structure, field names, and log format are
identical to a real run — swap in real API keys and drop `--dry-run` to hit
the live testnet endpoint and get real fills reflected in the same file.

## Error handling

- **Invalid input** (bad symbol, invalid side/type, non-numeric or ≤0
  quantity/price, missing price for LIMIT, missing stop-price for
  STOP_LIMIT) is caught in `validators.py` and reported before any network
  call is made.
- **API errors** (e.g. insufficient balance, invalid symbol per Binance,
  bad precision) raise `BinanceAPIError` in `client.py`, are logged with
  the full Binance error payload, and surfaced as a clean CLI message.
- **Network errors** (timeouts, DNS failures, connection refused) raise
  `BinanceNetworkError` and are handled the same way.
- Any other unexpected exception is caught at the top of `cli.py`, logged
  with a full traceback (`logger.exception`), and reported to the user
  without crashing with a raw stack trace.

## MARKET order fill confirmation

Binance's initial `POST /fapi/v1/order` response for a MARKET order can
sometimes still show `status=NEW` / `executedQty=0` for a brief moment
before the match engine catches up. To make sure the CLI output and logs
reflect the *true* outcome rather than that transient "just accepted"
state, `OrderManager` automatically re-checks (`GET /fapi/v1/order`) up to
3 times, 0.5s apart, if a MARKET order's initial response isn't already
`FILLED`. LIMIT and STOP_LIMIT orders are expected to stay open and are
not polled.

## Assumptions

- Binance Futures Testnet (USDT-M) is used, base URL
  `https://demo-fapi.binance.com` (Binance's current REST base URL for
  the futures testnet — the older `testnet.binancefuture.com` domain is
  still used only for the web dashboard / key generation), endpoint
  `/fapi/v1/order`.
- Implemented with plain `requests` + manual HMAC-SHA256 request signing
  rather than the `python-binance` SDK, to keep the signing/request logic
  transparent and dependency footprint minimal. Swapping in
  `python-binance` would only require changes inside `client.py`.
- `STOP_LIMIT` is implemented as Binance Futures' `STOP` order type (a
  stop order with both `price` and `stopPrice`), chosen as the bonus
  order type over OCO/TWAP/Grid since it's a single, simple REST call.
- Symbol validation is a lightweight sanity check (alphanumeric, min
  length) rather than validating against Binance's live exchange info,
  to keep the bot usable offline / in dry-run mode; Binance's own API
  will reject genuinely invalid symbols.
- `recvWindow` is fixed at 5000ms; timestamps are generated client-side
  at request time.

## Bonus implemented

- **Third order type**: `STOP_LIMIT` (see above).
- Clean CLI UX: descriptive `--help`, human-readable request/response
  summaries, and a `--dry-run` mode for testing without real credentials.
