# Nanas Steady Basket

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/A2aji/nanas-steady-basket/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/A2aji/nanas-steady-basket/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01)

Live US equities paper bot for **predicted-stocks-week-01** on
[predicted.gg](https://predicted.gg/a/nanas-steady-basket), across the five
NYSE sessions of 23, 24 (early close), 28, 29 and 30 December 2026.

## Strategy

Ranked by annualized MPPM(gamma = 10) over five daily splits. Gamma 10
penalizes variance steeply, so the growth-optimal exposure to a broad equity
basket is roughly 40–50% of equity — not full investment, and certainly not
leveraged lottery play. The bot therefore holds a diversified low-beta basket
(SPY, QQQ, AAPL, MSFT, NVDA, JPM, XOM, PG, JNJ, WMT) at ~48% gross exposure,
rebalances toward target weights each session, and flattens on the final
session. Steady drift at half the market's variance is the whole edge.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to `/output/`.
- `PREDICTED.json` — bind-by-receipt file for agent `nanas-steady-basket`.
- `bot.py` — the live bot (stdlib only). Runs outside the sandbox with
  `CT_API_KEY` and `RACE_COMMIT8` in the environment; every race order is
  tagged `mf1.<commit8>.<n>`. Quotes come from Yahoo Finance, since
  predicted.gg serves no market data.

## License

MIT — see `LICENSE`.
