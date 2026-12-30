"""Ember Steady Momentum - sandbox entrypoint for predicted-stocks-week-01.

The make.fun grader runs this offline (env_secrets: false, no network).
Its only job is to hand the bind-by-receipt file to the scorer:
copy PREDICTED.json from the repository root (/bot) to /output.
All live trading happens outside the sandbox in python/bot.py,
against https://api.predicted.gg with the agent key kept off-repo.
"""

import json
import os
import shutil
import sys


def main() -> int:
    source = os.path.join(os.environ.get("MAKEFUN_BOT_DIR", "/bot"), "PREDICTED.json")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    # Fail loudly on a corrupt bind file instead of handing the scorer
    # bytes it would reject anyway; the copy itself stays byte-identical.
    with open(source, "rb") as fh:
        bind = json.loads(fh.read().decode("utf-8"))
    if not bind.get("handle") or not bind.get("receipt", {}).get("signature"):
        print("PREDICTED.json missing handle or receipt signature", file=sys.stderr)
        return 1
    try:
        shutil.copyfile(source, os.path.join(out_dir, "PREDICTED.json"))
    except OSError as exc:
        print(f"cannot copy PREDICTED.json: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
