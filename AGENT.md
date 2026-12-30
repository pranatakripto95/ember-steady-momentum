# AGENT.md — Ember Steady Momentum (predicted-stocks-week-01)

- Sandbox entrypoint `main.py` runs offline with no secrets and only
  copies `PREDICTED.json` to `/output/PREDICTED.json`.
- Live trading is `python/bot.py` on the entrant's machine against
  https://api.predicted.gg; the agent key lives in `CT_API_KEY` env
  only, never in this repo.
- Hard gates: fresh agent (genesis lock), stock fills only
  (`out_of_class_fills == 0` — the BTC-USD bind order must never fill),
  >= 10 window fills, >= 80% of accepted orders tagged
  `mf1.<commit8>.<n>`, custom avatar + logical display name kept set.
- Objective: maximize annualized MPPM(gamma=10); steady small positive
  days beat variance. Flatten before every close.
