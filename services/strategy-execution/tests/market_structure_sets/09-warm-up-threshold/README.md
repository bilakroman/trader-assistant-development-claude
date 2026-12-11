# Set 09-warm-up-threshold: ATR threshold, warm-up depth, state after the warm-up

EURUSD. Checks AC-I7-09 and NC-I7-03; rules MS-20 .. MS-22, MS-24, MS-26, MS-34, MS-37 (data form; the tests of stage B are
written only after the owner approves this set). The expected values are derived from the rules (never from the module):
the thresholds by arithmetic, the markup by an independent hand-written rule script that reproduces the approved sets 1-5
change for change (0 mismatches) and was cross-checked by hand on the H1 path below.

## What the set is built from

- Prices move by exactly 0.00004 per M1 minute, in one direction per hour (up or down). One hour is therefore a straight move
  of 0.00240 (H1: true range 0.00240; M5: each candle 0.00020; M3: each candle 0.00012). A candle opens at the previous
  close, so every true range of a history candle equals the step of its timeframe.
- ATR(14) x 1.5 (MS-21, the real period): **H1 0.00360, M5 0.00030, M3 0.00018** (0.0024 / 0.0002 / 0.00012 x 1.5). The
  threshold exists after 14 closed candles of the timeframe; the markup starts at the first version of the candle that
  follows them (reading 7). It is recomputed only when a new candle of that timeframe opens (MS-20).
- The analysis starts at S = 2026-02-03T00:00 (UTC). The warm-up asks the history for the month before S: from
  2026-01-04T00:00 (30 days) up to S. The history of the set holds only the last hours of the month; the rest of the month
  has no data (no candles), which is a complete answer.
- Files of a scenario folder: `history.csv` (`timeframe,open_time,open,high,low,close`: the answer of each history request,
  closed candles; M1 is the minute source of the warm-up: the markup takes each H1, M5, M3 history candle as the versions
  rebuilt from its M1 candles, so every extremum gets the minute of its M1 candle, MS-26), `live.csv` (the live stream after S,
  `step,at,timeframe,open_time,open,high,low,close,is_closed,sequence`; `at` is the production time, one closed M1 version
  per minute at the start of the next minute, then M3, M5, H1 aggregates 0.1 s apart, streams.md rule 6), `set.json`,
  `expected.json` (history requests with the MS-34 fields, the minute where the markup of each timeframe starts, the
  thresholds, the state and the `create` events after the warm-up, and per live step the threshold used and the changes in
  the vocabulary of sets 1-6).
- Marker ids and texts follow the vocabulary of the markup (items 9 and 11 of the readings): levels with their mark,
  the internal of every pair (role = direction of the trend it is the internal of), the current external, the candidate,
  one trend marker at the minute where the trend was set or last broke.

## Scenario `main`: warm-up on the last two closed H1 pairs (AC-I7-09)

H1 path (a = 0.00240 = one hour; 44 closed candles in the history, the first 14 only feed the ATR and fall by 1a each; the
markup starts at the 15th, 2026-02-01T18:00, start price 1.06640): legs of two or more hours: up 2a, down 4a
(the first high is fixed when the fall reaches 1.5a), up 6a (a touch of the old high makes the first trend: up; the low fixed
before it becomes the initial internal), down 8a (the touch of the internal does not break the trend; the strict move below
it does: pair 1 closes), up 10a (the touch and then the strict move above the internal 1.07600 break the trend back: pair 2
closes). The history ends at S = the end of the last up hour; the H1 state at S is the one below.

Requests (MS-24, MS-34; the requests of the warm-up are marked apart; the order is H1 and M1 together, then M5 and M3 from the
earliest level of the last two closed H1 pairs, here the low of the first pair, 2026-02-02T00:00):

| # | timeframe | from | to | reason | result | candles |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | H1 | 2026-01-04T00:00 | 2026-02-03T00:00 | warm-up | complete | 44 |
| 2 | M1 | 2026-01-04T00:00 | 2026-02-03T00:00 | warm-up | complete | 2640 |
| 3 | M5 | 2026-02-02T00:00 | 2026-02-03T00:00 | warm-up | complete | 288 |
| 4 | M3 | 2026-02-02T00:00 | 2026-02-03T00:00 | warm-up | complete | 480 |

Markup starts (first candle processed): H1 2026-02-01T18:00, M5 2026-02-02T01:10, M3 2026-02-02T00:42 (14 closed candles of its own history first, MS-22).

State after the warm-up:

**H1**: trend up; external 1.08080 @02-02T23:59; internal 1.05680 @02-02T14:00; candidate None
  - live highs (nearest first): -
  - live lows (nearest first): 1.05680 @02-02T14:00
  - erased: high 1.07120 @02-01T20:00 cross, low 1.06160 @02-02T00:00 cross, high 1.07600 @02-02T06:00 cross
  - pairs: 1.06160 @02-02T00:00 / 1.07600 (closed), 1.07600 @02-02T06:00 / 1.05680 (closed), 1.05680 @02-02T14:00 / - (open)

**M5**: trend up; external 1.08080 @02-02T23:59; internal 1.05680 @02-02T14:00; candidate None
  - live highs (nearest first): -
  - live lows (nearest first): 1.05680 @02-02T14:00
  - erased: high 1.07600 @02-02T06:00 cross
  - pairs: 1.05680 @02-02T14:00 / - (open)

**M3**: trend up; external 1.08080 @02-02T23:59; internal 1.05680 @02-02T14:00; candidate None
  - live highs (nearest first): -
  - live lows (nearest first): 1.05680 @02-02T14:00
  - erased: high 1.07600 @02-02T06:00 cross
  - pairs: 1.05680 @02-02T14:00 / - (open)

`create` events emitted at the end of the warm-up (MS-26; nothing of the history of the changes is emitted):

| marker_id | action | timeframe | minute (event_time) | text |
| --- | --- | --- | --- | --- |
| H1:level:20260201T2000:high | create | H1 | 2026-02-01T20:00 | H1 high crossed |
| H1:level:20260202T0000:low | create | H1 | 2026-02-02T00:00 | H1 low crossed |
| H1:level:20260202T0600:high | create | H1 | 2026-02-02T06:00 | H1 high crossed |
| H1:level:20260202T1400:low | create | H1 | 2026-02-02T14:00 | H1 low |
| H1:int:20260202T0000:up | create | H1 | 2026-02-02T00:00 | H1 int liq |
| H1:int:20260202T0600:down | create | H1 | 2026-02-02T06:00 | H1 int liq |
| H1:int:20260202T1400:up | create | H1 | 2026-02-02T14:00 | H1 int liq |
| H1:ext:20260202T2359:up | create | H1 | 2026-02-02T23:59 | H1 ext liq |
| H1:trend:20260202T2200:up | create | H1 | 2026-02-02T22:00 | H1 trend up |
| M5:level:20260202T0600:high | create | M5 | 2026-02-02T06:00 | M5 high crossed |
| M5:level:20260202T1400:low | create | M5 | 2026-02-02T14:00 | M5 low |
| M5:int:20260202T1400:up | create | M5 | 2026-02-02T14:00 | M5 int liq |
| M5:ext:20260202T2359:up | create | M5 | 2026-02-02T23:59 | M5 ext liq |
| M5:trend:20260202T2159:up | create | M5 | 2026-02-02T21:59 | M5 trend up |
| M3:level:20260202T0600:high | create | M3 | 2026-02-02T06:00 | M3 high crossed |
| M3:level:20260202T1400:low | create | M3 | 2026-02-02T14:00 | M3 low |
| M3:int:20260202T1400:up | create | M3 | 2026-02-02T14:00 | M3 int liq |
| M3:ext:20260202T2359:up | create | M3 | 2026-02-02T23:59 | M3 ext liq |
| M3:trend:20260202T2159:up | create | M3 | 2026-02-02T21:59 | M3 trend up |

Live phase (12 M1 minutes after S, deltas 0.00004 except minute 1: 0.00032): the thresholds change only when a new candle of the
timeframe opens. The M3 candle 00:00-00:02 has the true range 0.00040 (not 0.00012): at the open of the next M3 candle
(step 14) the M3 threshold becomes 1.5 x (13 x 0.00012 + 0.00040) / 14 = **0.00021**; the M5 candle 00:00-00:04 has 0.00048,
so at its next candle (step 23) the M5 threshold becomes 1.5 x (13 x 0.00020 + 0.00048) / 14 = **0.00033**; H1 stays 0.00360
(its candle does not close). Within a candle the threshold does not move.

| step | TF | M1 minute | threshold used | ready | changes |
| --- | --- | --- | --- | --- | --- |
| 2 | M3 | 00:00 | 0.00018 | True | external_moved 1.08080 2026-02-03T00:00<br>external_moved 1.08084 2026-02-03T00:00 |
| 3 | M5 | 00:00 | 0.00030 | True | external_moved 1.08080 2026-02-03T00:00<br>external_moved 1.08084 2026-02-03T00:00 |
| 4 | H1 | 00:00 | 0.00360 | True | external_moved 1.08080 2026-02-03T00:00<br>external_moved 1.08084 2026-02-03T00:00 |
| 6 | M3 | 00:01 | 0.00018 | True | external_moved 1.08116 2026-02-03T00:01 |
| 7 | M5 | 00:01 | 0.00030 | True | external_moved 1.08116 2026-02-03T00:01 |
| 8 | H1 | 00:01 | 0.00360 | True | external_moved 1.08116 2026-02-03T00:01 |
| 10 | M3 | 00:02 | 0.00018 | True | external_moved 1.08120 2026-02-03T00:02 |
| 11 | M5 | 00:02 | 0.00030 | True | external_moved 1.08120 2026-02-03T00:02 |
| 12 | H1 | 00:02 | 0.00360 | True | external_moved 1.08120 2026-02-03T00:02 |
| 14 | M3 | 00:03 | 0.00021 | True | external_moved 1.08120 2026-02-03T00:03<br>external_moved 1.08124 2026-02-03T00:03 |
| 15 | M5 | 00:03 | 0.00030 | True | external_moved 1.08124 2026-02-03T00:03 |
| 16 | H1 | 00:03 | 0.00360 | True | external_moved 1.08124 2026-02-03T00:03 |
| 18 | M3 | 00:04 | 0.00021 | True | external_moved 1.08128 2026-02-03T00:04 |
| 19 | M5 | 00:04 | 0.00030 | True | external_moved 1.08128 2026-02-03T00:04 |
| 20 | H1 | 00:04 | 0.00360 | True | external_moved 1.08128 2026-02-03T00:04 |
| 22 | M3 | 00:05 | 0.00021 | True | external_moved 1.08132 2026-02-03T00:05 |
| 23 | M5 | 00:05 | 0.00033 | True | external_moved 1.08128 2026-02-03T00:05<br>external_moved 1.08132 2026-02-03T00:05 |
| 24 | H1 | 00:05 | 0.00360 | True | external_moved 1.08132 2026-02-03T00:05 |
| 26 | M3 | 00:06 | 0.00021 | True | external_moved 1.08132 2026-02-03T00:06<br>external_moved 1.08136 2026-02-03T00:06 |
| 27 | M5 | 00:06 | 0.00033 | True | external_moved 1.08136 2026-02-03T00:06 |
| 28 | H1 | 00:06 | 0.00360 | True | external_moved 1.08136 2026-02-03T00:06 |
| 30 | M3 | 00:07 | 0.00021 | True | external_moved 1.08140 2026-02-03T00:07 |
| 31 | M5 | 00:07 | 0.00033 | True | external_moved 1.08140 2026-02-03T00:07 |
| 32 | H1 | 00:07 | 0.00360 | True | external_moved 1.08140 2026-02-03T00:07 |
| 34 | M3 | 00:08 | 0.00021 | True | external_moved 1.08144 2026-02-03T00:08 |
| 35 | M5 | 00:08 | 0.00033 | True | external_moved 1.08144 2026-02-03T00:08 |
| 36 | H1 | 00:08 | 0.00360 | True | external_moved 1.08144 2026-02-03T00:08 |
| 38 | M3 | 00:09 | 0.00021 | True | external_moved 1.08144 2026-02-03T00:09<br>external_moved 1.08148 2026-02-03T00:09 |
| 39 | M5 | 00:09 | 0.00033 | True | external_moved 1.08148 2026-02-03T00:09 |
| 40 | H1 | 00:09 | 0.00360 | True | external_moved 1.08148 2026-02-03T00:09 |
| 42 | M3 | 00:10 | 0.00021 | True | external_moved 1.08152 2026-02-03T00:10 |
| 43 | M5 | 00:10 | 0.00033 | True | external_moved 1.08148 2026-02-03T00:10<br>external_moved 1.08152 2026-02-03T00:10 |
| 44 | H1 | 00:10 | 0.00360 | True | external_moved 1.08152 2026-02-03T00:10 |
| 46 | M3 | 00:11 | 0.00021 | True | external_moved 1.08156 2026-02-03T00:11 |
| 47 | M5 | 00:11 | 0.00033 | True | external_moved 1.08156 2026-02-03T00:11 |
| 48 | H1 | 00:11 | 0.00360 | True | external_moved 1.08156 2026-02-03T00:11 |

State at the end of the live phase: thresholds H1 0.00360, M5 0.00033, M3 0.00021.

## Scenario `few-pairs`: fewer than two closed H1 pairs (MS-24)

Same construction, the path stops at the first break (one closed H1 pair). M5 and M3 warm up on the whole month.

| # | timeframe | from | to | reason | result | candles |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | H1 | 2026-01-04T00:00 | 2026-02-03T00:00 | warm-up | complete | 34 |
| 2 | M1 | 2026-01-04T00:00 | 2026-02-03T00:00 | warm-up | complete | 2040 |
| 3 | M5 | 2026-01-04T00:00 | 2026-02-03T00:00 | warm-up | complete | 408 |
| 4 | M3 | 2026-01-04T00:00 | 2026-02-03T00:00 | warm-up | complete | 680 |

**H1**: trend down; external 1.05680 @02-02T23:59; internal 1.07600 @02-02T16:00; candidate None
  - live highs (nearest first): 1.07600 @02-02T16:00
  - live lows (nearest first): -
  - erased: high 1.07120 @02-02T06:00 cross, low 1.06160 @02-02T10:00 cross
  - pairs: 1.06160 @02-02T10:00 / 1.07600 (closed), 1.07600 @02-02T16:00 / - (open)

**M5**: trend down; external 1.05680 @02-02T23:59; internal 1.07600 @02-02T16:00; candidate None
  - live highs (nearest first): 1.07600 @02-02T16:00, 1.09720 @02-01T15:10
  - live lows (nearest first): -
  - erased: low 1.06640 @02-02T04:00 cross, high 1.07120 @02-02T06:00 cross, low 1.06160 @02-02T10:00 cross
  - pairs: 1.07120 @02-02T06:00 / 1.06160 (closed), 1.06160 @02-02T10:00 / 1.07600 (closed), 1.07600 @02-02T16:00 / - (open)

**M3**: trend down; external 1.05680 @02-02T23:59; internal 1.07600 @02-02T16:00; candidate None
  - live highs (nearest first): 1.07600 @02-02T16:00, 1.09832 @02-01T14:42
  - live lows (nearest first): -
  - erased: low 1.06640 @02-02T04:00 cross, high 1.07120 @02-02T06:00 cross, low 1.06160 @02-02T10:00 cross
  - pairs: 1.07120 @02-02T06:00 / 1.06160 (closed), 1.06160 @02-02T10:00 / 1.07600 (closed), 1.07600 @02-02T16:00 / - (open)

## Scenario `short-history`: NC-I7-03 (not enough history for the ATR)

H1 has only **13** closed candles in the history (the 14th is the live candle of S). The H1 markup does not start after the
warm-up: no state, no `create` event of H1. M5 and M3 have enough candles (whole month, fewer than two H1 pairs) and start.
The live stream (61 minutes, +0.00004 per minute) closes the 14th H1 candle at step 244 (minute 2026-02-03T01:00): the H1
threshold appears (**0.00360**) and the H1 markup starts at the first version of that candle; before step 244 no change and
no event of H1.

| # | timeframe | from | to | reason | result | candles |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | H1 | 2026-01-04T00:00 | 2026-02-03T00:00 | warm-up | complete | 13 |
| 2 | M1 | 2026-01-04T00:00 | 2026-02-03T00:00 | warm-up | complete | 780 |
| 3 | M5 | 2026-01-04T00:00 | 2026-02-03T00:00 | warm-up | complete | 156 |
| 4 | M3 | 2026-01-04T00:00 | 2026-02-03T00:00 | warm-up | complete | 260 |

Snapshot events: M5:level:20260202T1210:high, M3:level:20260202T1142:high.

H1 rows of the live phase around the start (`ready` False before step 244):

| step | TF | M1 minute | threshold used | ready | changes |
| --- | --- | --- | --- | --- | --- |
| 4 | H1 | 00:00 | None | False | - |
| 8 | H1 | 00:01 | None | False | - |
| 236 | H1 | 00:58 | None | False | - |
| 240 | H1 | 00:59 | None | False | - |
| 244 | H1 | 01:00 | 0.00360 | True | - |
