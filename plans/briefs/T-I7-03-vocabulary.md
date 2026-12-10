# The markup vocabulary of the module (lead's decision, T-I7-00; shared by T-I7-03-1, T-I7-03-2, T-I7-03-3, T-I7-04-*)

The domain of one timeframe takes one **candle version** of that timeframe together with the **minute** it was
produced in (the `open_time` of the M1 candle of that moment; in a set this is a column) and returns an ordered tuple
of **markup changes**. The sets' `expected.json` uses exactly these names; the module's value objects carry the same
names and fields (the Python class names may differ; a test adapter maps them 1:1).

Order of the changes of one version: the new prices of the version in the order of MS-5 (the side farther from
`close` first); for each new price: erasing (MS-7, MS-8: `level_erased`, `erase_kind_changed`), then the extremum and
the fixing (MS-9, MS-10: `level_fixed`), then liquidity, trend and pairs (MS-12 .. MS-18), in the order the rules
apply them.

| change | fields | rule |
| --- | --- | --- |
| `level_fixed` | `side` (`high`/`low`), `price`, `minute` (minute of the extremum) | MS-9, MS-10 |
| `level_erased` | `side`, `price`, `minute` (of the level), `kind` (`touch`/`cross`) | MS-7, MS-8 |
| `erase_kind_changed` | `side`, `price`, `minute` (of the level), `kind` (`cross`) | MS-8 |
| `trend_set` | `direction` (`up`/`down`) | MS-12 |
| `trend_break` | `direction` (the new one) | MS-16 |
| `external_moved` | `price`, `minute` (also its first placement) | MS-12, MS-13, MS-15, MS-16 |
| `internal_fixed` | `price`, `minute` | MS-12, MS-15, MS-16 |
| `candidate_moved` | `price`, `minute` (also its first appearance) | MS-14 |
| `candidate_reset` | - | MS-15, MS-16 |
| `pair_opened` | `internal` (price), `internal_minute` | MS-17 |
| `pair_closed` | `internal`, `external` (prices), `internal_minute`, `external_minute` | MS-17, MS-18 |

Prices are decimal strings with the digits of the set (`"1.08550"`); minutes are `YYYY-MM-DDTHH:MM` UTC. A version that
is older than the current candle (MS-6) gives no change. A version that brings no new price gives no change.

## Marker events (set 10, MS-38 .. MS-42)
Produced by the part of the domain that keeps H1, M5, M3 together (storage MS-27) from the changes above:
`{marker_id, action (create|update|hide), timeframe, minute (event_time, MS-40), text}`.
- `marker_id` = `<TF>:<kind>:<YYYYMMDDTHHMM>:<role>`: level `H1:level:20260105T0504:high`; external liquidity
  `H1:ext:<minute of its place>:down` (role = trend direction); internal `H1:int:<minute>:down`; candidate
  `H1:cand:<minute>:down`; trend break `H1:break:<minute of the break>:up`; trend at the start `H1:trend:<minute>:down`.
- texts: `H1 high`, `H1 low`; on erasing `update` with `H1 high touched` / `H1 high crossed`; `H1 ext liq`,
  `H1 int liq`, `H1 candidate`; `H1 trend down`; `trend break H1`.
- a level: `create` at the minute of its extremum; erasing and touch->cross: `update` of the same id (minute = the
  minute of the erasing); a moving liquidity or candidate: `hide` of the old id + `create` of a new id at the new
  minute; `candidate_reset`: `hide`; levels of M5 and M3 that leave the storage (beyond the last 4 **closed** H1
  pairs): `hide`; H1 levels are never hidden.
