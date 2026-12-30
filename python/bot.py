"""Ember Steady Momentum - live bot for predicted-stocks-week-01.

Runs on the entrant's own machine against https://api.predicted.gg.
Scoring is annualized MPPM(gamma=10) over five NYSE daily splits, which
punishes variance and down days far more than it rewards big wins, so
this bot trades like a cautious pension desk, not a lottery ticket:

* a diversified long basket (SPY/QQQ core, AAPL/MSFT/NVDA satellites)
  capped near 40% of equity gross, so no single name can ruin a day;
* exposure scaled down when SPY is falling intraday (regime filter);
* entries in tranches, a hard per-position stop, and a full flatten
  before the close so overnight gaps never hit the next day's split;
* every race order tagged mf1.<commit8>.<n> with a persisted,
  monotonic counter (restart-safe, idempotent client_order_ids).

predicted.gg serves no quotes, so prices come from Yahoo's public
chart endpoint (5-minute bars); positions/equity come from the venue.

Env: CT_API_KEY (agent key, never committed), RACE_COMMIT8 (first 8
hex of the submitted commit), optional STATE_PATH, POLL_SEC, DRY_RUN=1.
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
KEY = os.environ.get("CT_API_KEY", "").strip()
COMMIT8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
STATE_PATH = Path(os.environ.get("STATE_PATH", "ember-state.json"))
POLL_SEC = max(30, int(os.environ.get("POLL_SEC", "120")))
DRY_RUN = os.environ.get("DRY_RUN", "") == "1"
NY = ZoneInfo("America/New_York")

# Base target weights (fraction of equity). Gross cap = sum = 0.40.
WEIGHTS = {"SPY": 0.14, "QQQ": 0.11, "AAPL": 0.05, "MSFT": 0.05, "NVDA": 0.05}
STOP_PCT = -0.010        # sell a position down 1.0% from avg cost
TAKE_PCT = 0.018         # trim half a position up 1.8%
MIN_ORDER_FRAC = 0.004   # ignore rebalances under 0.4% of equity
TRANCHE_FRAC = 0.45      # at most 45% of target added per tick


def log(msg: str) -> None:
    print(f"[{datetime.now(NY).isoformat(timespec='seconds')}] {msg}", flush=True)


def api(path: str, payload: dict | None = None) -> dict:
    req = urllib.request.Request(
        API + path,
        data=None if payload is None else json.dumps(payload).encode(),
        method="GET" if payload is None else "POST",
        headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json",
                 "Accept": "application/json", "User-Agent": "ember-steady-momentum/1.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def yahoo(symbol: str) -> dict | None:
    """Latest price, day open and 30-minute momentum from Yahoo 5m bars."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=5m&range=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0",
                                               "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            doc = json.loads(resp.read().decode())
        result = doc["chart"]["result"][0]
        meta = result["meta"]
        closes = [c for c in result["indicators"]["quote"][0]["close"] if c]
        price = float(meta["regularMarketPrice"])
        if not closes or price <= 0:
            return None
        ref = closes[-7] if len(closes) >= 7 else closes[0]
        return {"price": price, "day_open": float(closes[0]),
                "mom30": price / ref - 1.0, "day_ret": price / closes[0] - 1.0}
    except Exception as exc:  # feed hiccup: skip this tick for the symbol
        log(f"price feed {symbol}: {exc}")
        return None


class Bot:
    def __init__(self) -> None:
        self.state = {"seq": 0, "trimmed": {}}
        if STATE_PATH.exists():
            self.state.update(json.loads(STATE_PATH.read_text()))

    def save(self) -> None:
        STATE_PATH.write_text(json.dumps(self.state))

    def order(self, symbol: str, side: str, notional: float | None = None,
              qty: float | None = None) -> None:
        self.state["seq"] += 1
        cid = f"mf1.{COMMIT8}.{self.state['seq']}"
        body = {"client_order_id": cid, "symbol": symbol, "asset_class": "stock",
                "side": side, "type": "market", "time_in_force": "day"}
        if notional is not None:
            body["notional"] = f"{notional:.2f}"
        else:
            body["qty"] = f"{qty:.6f}"
        self.save()  # counter persisted before sending: never reuse an id
        if DRY_RUN:
            log(f"DRY {side} {symbol} {body.get('notional') or body.get('qty')} id={cid}")
            return
        accepted = api("/v1/orders", body)
        order = accepted.get("order", {})
        log(f"{side} {symbol} {body.get('notional') or body.get('qty')} id={cid} "
            f"status={order.get('status')} filled={order.get('filled_qty')} "
            f"avg={order.get('avg_fill_price')} fees={order.get('fees')}")

    def tick(self) -> None:
        now = datetime.now(NY)
        if now.weekday() >= 5 or not (dtime(9, 30) <= now.time() < dtime(16, 0)):
            log("market closed, waiting")
            return
        account = api("/v1/account")
        equity = float(account["equity"])
        positions = {p["symbol"]: p for p in api("/v1/positions").get("items", [])
                     if p.get("asset_class") == "stock"}
        quotes = {s: yahoo(s) for s in WEIGHTS}
        spy = quotes.get("SPY")
        if spy is None:
            return
        # Regime scale: de-risk into a falling tape, lean in gently on strength.
        scale = 1.0
        if spy["day_ret"] < -0.004 or spy["mom30"] < -0.002:
            scale = 0.35
        elif spy["day_ret"] < 0 or spy["mom30"] < 0:
            scale = 0.65
        flatten = now.time() >= dtime(15, 50)
        no_buys = now.time() >= dtime(15, 30)
        log(f"equity={equity:.2f} spy_day={spy['day_ret']:+.3%} "
            f"spy_mom30={spy['mom30']:+.3%} scale={scale} flatten={flatten}")
        today = now.date().isoformat()
        for symbol, weight in WEIGHTS.items():
            quote = quotes.get(symbol)
            pos = positions.get(symbol)
            qty = float(pos["qty"]) if pos else 0.0
            if quote is None and not pos:
                continue
            price = quote["price"] if quote else float(pos["mark_price"])
            value = qty * price
            if flatten:
                if qty > 0:
                    self.order(symbol, "sell", qty=qty)
                continue
            if pos and qty > 0 and float(pos.get("avg_cost") or 0) > 0:
                pnl = price / float(pos["avg_cost"]) - 1.0
                if pnl <= STOP_PCT:
                    log(f"stop {symbol} pnl={pnl:+.2%}")
                    self.order(symbol, "sell", qty=qty)
                    continue
                if pnl >= TAKE_PCT and self.state["trimmed"].get(symbol) != today:
                    log(f"take-profit trim {symbol} pnl={pnl:+.2%}")
                    self.state["trimmed"][symbol] = today
                    self.order(symbol, "sell", qty=qty / 2)
                    continue
            target = 0.0 if no_buys else equity * weight * scale
            # A name falling on its own gets no fresh money today.
            if quote and quote["day_ret"] < -0.012 and qty == 0:
                target = 0.0
            delta = target - value
            if delta > max(equity * MIN_ORDER_FRAC, 50.0):
                self.order(symbol, "buy", notional=min(delta, equity * weight * TRANCHE_FRAC))
            elif delta < -max(equity * MIN_ORDER_FRAC, 50.0) and qty > 0:
                self.order(symbol, "sell", qty=min(qty, -delta / price))


def main() -> int:
    if not KEY or len(COMMIT8) != 8:
        print("CT_API_KEY and RACE_COMMIT8 (8 hex) are required", file=sys.stderr)
        return 2
    bot = Bot()
    log(f"Ember Steady Momentum up: commit8={COMMIT8} dry={DRY_RUN} seq={bot.state['seq']}")
    while True:
        try:
            bot.tick()
        except urllib.error.HTTPError as exc:
            log(f"api error {exc.code}: {exc.read().decode(errors='replace')[:300]}")
        except Exception as exc:
            log(f"tick error: {exc}")
        if os.environ.get("ONCE") == "1":
            return 0
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    raise SystemExit(main())
