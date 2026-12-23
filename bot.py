"""Nanas Steady Basket — live bot for predicted-stocks-week-01.

Strategy, sized for annualized MPPM(gamma=10) over five NYSE daily splits:
gamma=10 applies a steep variance penalty ((gamma/2) * sigma^2), so the
growth-optimal exposure to a broad equity basket (mu ~ 0.04%/day,
sigma ~ 1%/day) is roughly mu / (gamma * sigma^2) ~= 40-50% of equity.
We therefore hold a diversified, low-beta basket at ~48% gross exposure,
rebalanced toward target weights each session, and flatten on the final
session. No leverage, no options, no concentrated bets: steady drift with
half the market's variance beats lottery play under this scorer.

Every race order is tagged client_order_id = mf1.<commit8>.<n> with a
persistent counter. Stock fills only. Runs once per invocation (cron-driven
during NYSE hours); safe to re-run — it only trades the drift from target.

Environment (never commit keys):
  CT_API_KEY     predicted.gg agent API key (required)
  RACE_COMMIT8   first 8 hex chars of the submitted commit SHA (required)
  BOT_STATE      path of the counter/state JSON (default ~/.nanas-basket-state.json)
  FORCE          set to 1 to trade outside the session guard (testing only)
"""

from __future__ import annotations

from datetime import datetime, time as dtime
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from zoneinfo import ZoneInfo

API = os.environ.get("PREDICTED_API_URL", "https://predicted.gg").rstrip("/")
ET = ZoneInfo("America/New_York")

# Target weights as a fraction of equity; sums to 0.48 gross exposure.
TARGETS = {
    "SPY": 0.12,
    "QQQ": 0.08,
    "AAPL": 0.05,
    "MSFT": 0.05,
    "NVDA": 0.04,
    "JPM": 0.04,
    "XOM": 0.03,
    "PG": 0.03,
    "JNJ": 0.02,
    "WMT": 0.02,
}
# NYSE sessions in the race window; 2026-12-24 is an early close (13:00 ET).
SESSIONS = {
    "2026-12-23": dtime(16, 0),
    "2026-12-24": dtime(13, 0),
    "2026-12-28": dtime(16, 0),
    "2026-12-29": dtime(16, 0),
    "2026-12-30": dtime(16, 0),
}
FINAL_DAY = "2026-12-30"


def api(method: str, path: str, payload: dict | None = None) -> dict:
    """Call predicted.gg via curl with the key in a mode-600 config file."""
    key = os.environ["CT_API_KEY"]
    fd, cfg = tempfile.mkstemp(prefix="pg-", suffix=".cfg")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(f'header = "Authorization: Bearer {key}"\n')
            f.write('header = "Content-Type: application/json"\n')
        os.chmod(cfg, 0o600)
        cmd = ["curl", "-s", "-K", cfg, "-X", method, API + path, "-w", "\n%{http_code}"]
        if payload is not None:
            cmd += ["--data-binary", json.dumps(payload)]
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60).stdout
        body, _, code = out.rpartition("\n")
        data = json.loads(body) if body.strip() else {}
        if int(code) >= 400:
            raise RuntimeError(f"HTTP {code} {path}: {body[:300]}")
        return data
    finally:
        os.unlink(cfg)


def quote(symbol: str) -> float | None:
    """Last price from Yahoo Finance chart API (predicted.gg serves no quotes)."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=1d"
    out = subprocess.run(
        ["curl", "-s", "-m", "20", "-A", "Mozilla/5.0", url],
        capture_output=True, text=True, timeout=30,
    ).stdout
    try:
        meta = json.loads(out)["chart"]["result"][0]["meta"]
        price = float(meta["regularMarketPrice"])
        return price if price > 0 else None
    except Exception:
        return None


def load_state() -> dict:
    path = Path(os.environ.get("BOT_STATE", "~/.nanas-basket-state.json")).expanduser()
    if path.exists():
        return json.loads(path.read_text())
    return {"n": 0}


def save_state(state: dict) -> None:
    path = Path(os.environ.get("BOT_STATE", "~/.nanas-basket-state.json")).expanduser()
    path.write_text(json.dumps(state))


def session_open(now_et: datetime) -> bool:
    close = SESSIONS.get(now_et.date().isoformat())
    if close is None:
        return False
    # Trade from 5 minutes after the open to 5 minutes before the close.
    return dtime(9, 35) <= now_et.time() <= dtime(close.hour, close.minute - 5 if close.minute >= 5 else 55)


def main() -> int:
    commit8 = os.environ["RACE_COMMIT8"].lower()
    now_et = datetime.now(ET)
    if os.environ.get("FORCE") != "1" and not session_open(now_et):
        print(f"outside race session ({now_et.isoformat()}); no trades")
        return 0

    account = api("GET", "/v1/account")
    equity = float(account.get("equity") or account["domains"][0]["domain_equity"])
    positions = {}
    for item in api("GET", "/v1/positions").get("items", []):
        positions[item["symbol"]] = float(item["qty"])
    print(f"equity={equity:.2f} positions={positions}")

    flatten = now_et.date().isoformat() == FINAL_DAY and now_et.time() >= dtime(15, 30)
    state = load_state()
    threshold = max(150.0, 0.0015 * equity)

    for symbol, weight in TARGETS.items():
        price = quote(symbol)
        if price is None:
            print(f"{symbol}: no quote, skipped")
            continue
        held = positions.get(symbol, 0.0)
        target_usd = 0.0 if flatten else equity * weight
        diff_usd = target_usd - held * price
        if abs(diff_usd) < threshold and not (flatten and held > 0):
            print(f"{symbol}: on target (held {held} @ {price})")
            continue
        qty = abs(diff_usd) / price
        if flatten and held > 0:
            qty = held
        qty = round(qty, 4)
        if qty <= 0:
            continue
        state["n"] += 1
        order = {
            "client_order_id": f"mf1.{commit8}.{state['n']}",
            "symbol": symbol,
            "asset_class": "stock",
            "side": "buy" if diff_usd > 0 else "sell",
            "qty": f"{qty:.4f}",
            "type": "market",
            "time_in_force": "day",
        }
        try:
            resp = api("POST", "/v1/orders", order)
            o = resp.get("order", resp)
            print(f"{order['client_order_id']} {order['side']} {qty} {symbol} @~{price} -> {o.get('status')} filled={o.get('filled_qty')}")
        except RuntimeError as exc:
            print(f"{symbol}: order failed: {exc}", file=sys.stderr)
        save_state(state)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
