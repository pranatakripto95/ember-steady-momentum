[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/pranatakripto95/ember-steady-momentum/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/pranatakripto95/ember-steady-momentum/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

# Ember Steady Momentum

A live US equities paper-trading bot for the make.fun
**predicted-stocks-week-01** race on [predicted.gg](https://predicted.gg):
five NYSE sessions (23, 24, 28, 29, 30 Dec 2026), scored by annualized
MPPM(gamma = 10) over the daily splits. Gamma 10 punishes variance and
down days hard, and paid places require beating the cash par floor, so
the strategy is built for small, steady, positive days — not lottery
trades.

## Strategy

- **Diversified long basket, capped gross.** SPY 14% + QQQ 11% core,
  AAPL / MSFT / NVDA 5% each — about 40% of equity at full scale, so no
  single name (or the whole basket on a normal bad day) can produce a
  ruinous split.
- **Regime scaling.** Exposure scales to 65% when SPY is soft intraday
  and 35% when SPY is down more than 0.4% on the day or falling over
  the last 30 minutes. A name down over 1.2% on its own gets no fresh
  money that day.
- **Tranche entries, hard stops, daily flatten.** Buys add at most 45%
  of a target per tick; a position down 1.0% from average cost is sold;
  half a position up 1.8% is trimmed once a day; everything is flat by
  15:50 ET so overnight gaps never land in the next day's split.
- **Prices** come from Yahoo's public 5-minute chart feed (predicted.gg
  serves no quotes); equity, positions and fills come from the venue.

## Layout

- `main.py` — make.fun sandbox entrypoint (offline, no secrets): copies
  `PREDICTED.json` to `/output/PREDICTED.json` for the scorer.
- `PREDICTED.json` — bind-by-receipt: one resting far-below-touch
  BTC-USD limit order carrying the deterministic `mf1:` nonce, with
  the venue's signed receipt. It never fills.
- `python/bot.py` — the live bot. Every race order is tagged
  `mf1.<commit8>.<n>` with a persisted monotonic counter.
- `python/bind.py` — places the bind order and writes `PREDICTED.json`.

## Running it

```sh
export CT_API_KEY=<predicted.gg agent key>   # never committed
export RACE_COMMIT8=<first 8 hex of the submitted commit>
python3 python/bot.py
```

Paper trading only; no real capital is involved anywhere in this race.
