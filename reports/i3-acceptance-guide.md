# AC-I3-17: owner acceptance guide

Prepared 2026-11-24. `deploy/.env` (git-ignored) already holds the replay configuration with `HISTDATA_DIR=/home/roman/mac/histdata/merged`.

## 0. One-time start (destroys the working volumes of iteration 2 and rotates the secrets; needs the owner's yes)

```bash
make clean
make secrets
make set-password
make import-histdata
make up
```

Open http://127.0.0.1:8080 and log in with the account that `make set-password` created.

## (a) Replay on the real files
Watch M1, M5 and H1 candles arrive at the default speed (5 candles per second); switch the timeframes; `source-label` shows `histdata`.

## (b) The five strategies
For each id set `DEFAULT_STRATEGY_ID=<id>` in `deploy/.env`, run `make up`, press the run start on the first candle and look at the markers:
`every-fifth-candle` (MARKER), `demo-buy` (BUY 1, BUY 2, ...), `demo-sell` (SELL 1, ...), `demo-message` (MESSAGE with H1 O/H/L/C), `demo-h1-direction` (BUY: H1 up / SELL: H1 down).

## (c) Axis time zone
Set `REPLAY_START_TIME=2025-01-15T00:00:00Z` (winter), restart `market-data` (`docker compose -p trader-assistant -f deploy/compose.yaml --env-file deploy/.env.example --env-file deploy/.env up -d market-data`), open the tooltip or REST of a candle and compare its UTC `open_time` with the axis label; repeat with `2025-07-15T00:00:00Z` (summer). Expected: axis = UTC + the browser zone's offset for that date (`Europe/Kyiv`: +2 h winter, +3 h summer).

After acceptance: restore `REPLAY_START_TIME=` in `deploy/.env`; merging `integration/i3` into `main` only on the owner's word.
