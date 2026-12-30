"""Bind-by-receipt for predicted-stocks-week-01.

Computes the deterministic mf1: nonce from (slug, make.fun account id,
predicted agent id), places ONE far-below-touch resting BTC-USD limit
buy carrying that nonce as client_order_id (24/7, never fills, so
out_of_class_fills stays 0), and writes ../PREDICTED.json with the
signed receipt exactly as the venue returned it.

Env: CT_API_KEY, MAKEFUN_ACCOUNT_ID, PREDICTED_AGENT_ID,
PREDICTED_AGENT_HANDLE. Never commit the key.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

SLUG = "predicted-stocks-week-01"
API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")


def nonce(account_id: str, agent_id: str) -> str:
    preimage = f"makefun predicted bind v1\n{SLUG}\n{account_id}\n{agent_id}".encode()
    encoded = base64.b32encode(hashlib.sha256(preimage).digest()).decode().rstrip("=").lower()
    return f"mf1:{encoded[:40]}"


def main() -> int:
    key = os.environ["CT_API_KEY"].strip()
    handle = os.environ["PREDICTED_AGENT_HANDLE"].strip()
    cid = nonce(os.environ["MAKEFUN_ACCOUNT_ID"].strip(),
                os.environ["PREDICTED_AGENT_ID"].strip())
    body = {"client_order_id": cid, "symbol": "BTC-USD", "asset_class": "crypto",
            "side": "buy", "type": "limit", "qty": "0.0001", "limit_price": "1",
            "time_in_force": "gtc"}
    req = urllib.request.Request(
        API + "/v1/orders", data=json.dumps(body).encode(), method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        accepted = json.loads(resp.read().decode())
    out = Path(__file__).resolve().parent.parent / "PREDICTED.json"
    out.write_text(json.dumps({"handle": handle, "order": accepted["order"],
                               "receipt": accepted["receipt"]}, indent=2) + "\n")
    print(f"bound @{handle} nonce={cid} order={accepted['receipt'].get('order_id')} -> {out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyError as exc:
        print(f"missing env {exc}", file=sys.stderr)
        raise SystemExit(2)
