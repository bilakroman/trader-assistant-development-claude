# T-I3-03 strategy-execution: strategy interface, warm-up, demo strategies

Complexity: standard
Depends on: -
Can run in parallel with: T-I3-01, T-I3-02, T-I3-05

## Goal

The strategy interface has a main and extra timeframes and a context; runs warm
up from history and read several timeframes; five demo strategies produce all
event types.

## Allowed paths

`services/strategy-execution/**`, the `strategy-execution` entry of
`deploy/compose.yaml`, `deploy/.env.example` (its variables only).

## Contracts

`candle-message.schema.json`, `strategy-event-message.schema.json`,
`run-status.schema.json`, `commands.md`, `streams.md` (candles rules 4, 6, 9;
events rule 4), `docs/design-i3.md` ("strategy-execution").

## Deliverables

1. Domain: `Strategy` (new signature), `StrategyContext`, `CandleWindows`, the
   five strategies with the exact rules of the design table; unit tests with
   hand-made candle sequences for every rule (including the first call of
   `demo-message`, a doji hour, gaps, no look-ahead).
2. Port `CandleHistory` and adapter `MarketDataHistoryClient`; `StartRun`
   sequence "subscribe, buffer, warm up, apply" with unit tests using fakes.
3. Run loop: key filter, closed candles only, `data_rewound` failure,
   `start_rejected` for unknown strategy, mismatching timeframe or unserved
   timeframe; `run_candles_processed_total`.
4. Catalog factory registration; iteration 2 strategy adapted without changing
   its behaviour.
5. Integration test against compose Kafka and a stub `market-data` (REST and a
   scripted stream): each strategy against its oracle; warm-up; rewind.

## Verification

- `make test` and `make lint` (ruff, mypy --strict, pytest, boundary check)
  exit 0.
- The integration test passes; every observed message validates.
- Container memory with one run after 5 minutes is below 384 MiB.
