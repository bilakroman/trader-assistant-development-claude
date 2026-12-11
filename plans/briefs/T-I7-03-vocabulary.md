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

## Readings decided (2026-12-10; source: report of T-I7-03-2, "Deviations", items 1-12)
The sets (T-I7-03-1, 04-3) and the module (T-I7-03-2) follow these. Items marked **owner** were asked and answered.
1. Order of changes within one price: MS-15 fixing: `pair_closed`, `internal_fixed`, `pair_opened`, `candidate_reset`,
   `external_moved`; trend break: `trend_break`, `pair_closed`, `internal_fixed`, `pair_opened`, `candidate_reset`
   (if a candidate existed), `external_moved`; first trend: `trend_set`, `external_moved`, `internal_fixed`,
   `pair_opened` (lead).
2. Erasing within one price: `erase_kind_changed` first, then new erasings; highs before lows; nearest first (lead).
3. **owner**: a price equal to the external or the candidate at a later minute moves its minute (`external_moved` /
   `candidate_moved` with the same price; markers: hide + create); same price and minute: nothing. A touch of the
   external fixes the candidate (MS-15).
4. MS-12 origin: the current (unfixed) extremum when it is searched on that side, otherwise the last fixed level of
   that side (lead).
5. **owner**: MS-11 is the consequence of MS-5 + MS-9: a dip below the threshold changes nothing; a dip of the
   threshold or more that extends the candle fixes, also inside a candle (as the prototype).
6. MS-5 tie: equally far from `close` -> the high first; high = low -> one price (lead).
7. ATR: simple mean of the last N true ranges (as the ATR of MetaTrader); TR with the previous close, the first candle
   high - low; a candle is closed when a later candle's version arrives; ready after N closed candles; recomputed
   only when a new candle opens; no markup (state, events) before ready, start at the first version of the candle at
   whose open it became ready (lead).
8. MS-8 finality: final when a new level of the **same** side is fixed (lead).
9. Markers: `external_moved` = hide old ext + create new (also when it just became the final external of a closed
   pair); same minute: no event. Former internals keep their markers. **owner**: the `int` markers of M5/M3 pairs
   that leave the storage (MS-27, MS-41) are **hidden** with their levels. Role of an `int` id = direction of the
   trend it is the internal of; `hide` carries the last text (lead).
10. Storage boundary: earliest point (internal or external) of the last 4 closed H1 pairs, applied when an H1 pair
    closes; M5/M3 drop levels (live and erased) earlier than it, levels absorbed by kept levels, closed pairs whose
    internal is earlier (and hide their `int` markers, item 9). Fewer than 4 closed H1 pairs: nothing dropped (lead).
11. Snapshot (MS-26): levels with marks, one trend marker `<TF>:trend:<minute of set or last break>:<dir>`, internals
    of the kept pairs, current external and candidate; ids equal those of the live translation (lead).
12. The minute of a version is a parameter; the module checks only that it is timezone-aware (lead).
13. (T-I7-03-1 question, lead 2026-12-10) Item 10 "levels absorbed by kept levels" = the absorbed lists (MS-10
    buffers) of kept levels lose their entries earlier than the boundary; no extra event (as the module does). The
    minute of a `hide` = the minute of the version that causes it (MS-40). Trend and trend-break markers are never
    hidden in the live translation.
