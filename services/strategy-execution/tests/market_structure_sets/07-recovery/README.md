# Set 07-recovery: missing versions, a lost M1 range, late versions (AC-I7-10)

EURUSD, 2026-01-12 from 10:00, UTC. Rules: MS-29 .. MS-36 (stage A: data only; the tests are written after the owner approves).
The expected results are derived from the rules by a separate hand-written reference of the rules (not from the module).

## The stream

- `candles.csv` rows, in order of arrival: `step,kind,at,timeframe,open_time,open,high,low,close,is_closed,sequence,request`.
  `kind` is `live` (a version delivered at the moment `at`, UTC `HH:MM:SS.s`, the production time `produced_at`) or `history` (one
  M1 candle returned by a history request; `request` names the range). Live M1 is delivered twice a minute: the open version at
  :30 and the closed version at :00 of the next minute, so the interval between versions is 30 s and the deadline of a
  version is **2/3 of it = 20 s** after its production (MS-33; in a real minute stream 40 s). After each M1 version the market
  data aggregates follow 0.1 s apart in the order M3, M5, H1 (streams.md rule 6); there is no deadline before the interval is known
  (the first two M1 versions).
- Prices rise 0.00010 a minute from 1.10000 (open version: +0.00005, closed version: +0.00010) up to minute 10:35, then fall
  by the same step to 10:40. The threshold of every timeframe is fixed: 0.00030. The H1 candle 10:00 never makes a new low
  while the price is above its open, so H1 has no change in the fall (MS-5: only an extension of the candle is a new price).
- Every row is processed alone by the rules; `expected.json` has per step the `feeds` (the versions the markup takes, with the M1
  minute they reflect, the origin real / restored / real after restored / recomputed, and the OHLC), the `changes` of the markup
  (vocabulary of sets 1-6), the history `requests` with the MS-34 fields, the `synchronized_moment` (the newest M1 minute up to
  which every timeframe is resolved, MS-31), a `skipped` note for a version that was dropped, and at the end the
  completeness table (MS-36). `expected-switch-off.json` is the same stream with the switch of late versions off (MS-35).
- All timeframes share the stream; the scenarios damage the M5 versions only (and the M1 range), so each scenario shows one rule.

## Scenarios (minute of the M1 version / what is damaged / what the rules require)

| id | minute | damage | required |
| --- | --- | --- | --- |
| S1 | 10:12 | the M5 version after the open M1 version is lost | not taken at the deadline of the M1 version (20 s): rebuilt from M1 and taken, origin `restored` (MS-32, MS-33) |
| S2 | 10:20-10:21 | M1 versions 10:20 open and closed and 10:21 open are lost, M3/M5/H1 with them | the jump of the M1 sequence: request of the M1 range 10:20 - 10:21 to the history (reason: candle did not arrive), logged with the MS-34 fields; everything after it waits; the answer restores 10:20 for M3, M5, H1, then the waiting rows go on (MS-32, MS-31) |
| S3 | 10:25 | the M5 version after the closed M1 version arrives 25 s late (after the deadline); the late version has a high 0.00004 above the M1 version (see note B) | row 1 of the table of MS-35: nothing processed after it, extends the candle: taken (`real after restored`) |
| S4 | 10:28 | the M5 version after the open M1 version arrives 55 s late, the version after the closed one never arrives; the late one has a high 0.00007 above (note B) | row 2: the restored later version exists, the late one extends: taken, then the later version is recomputed from the lower candles (the recomputed one does not go beyond the bounds: nothing more) |
| S5 | 10:31 | the M5 version after the open M1 version arrives 40 s late, after the real version of the closed M1 version | row 3: the real later version was processed: skipped |
| S6 | 10:33 | the M5 version after the open M1 version arrives 25 s late and equals the restored one | row 4: does not extend: skipped |

Note B (for the owner): rows 1 and 2 need a late version that goes beyond what was restored from M1. From a complete M1
stream this cannot happen (an aggregate never has a price that its own M1 versions lack). The set therefore models it by an
aggregate that includes a price from an M1 version that the strategy did not receive (a loss inside the minute). It is the
only deviation from a stream built from M1 alone. The second half of row 2 (the recomputed later version goes beyond the
bounds, then it is taken too) is NOT in the data: it needs the M1 tape to change after the restoration, which the stream
cannot do; the module's unit tests cover it, and the owner decides whether the set must show it.

## Rows that differ from the normal flow (switch ON)

Normal flow of the other rows: every real version is taken as it arrives, the sync moment is the previous minute while the
versions of the current minute are not all taken. Steps listed:

| step | at | row | the run does | skipped / waits | requests | sync moment | rule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 100 | 10:13:00.0 | M1 10:12 C 10130 | M5 10:10 @10:12 H 10125 (restored) | - | - | 10:11 | MS-32, MS-33 |
| 160 | 10:22:00.0 | M1 10:21 C 10220 | - | - | M1 10:20-10:21, candle did not arrive, complete | 10:19 | MS-32, MS-34 |
| 161 | 10:22:00.1 | M3 10:21 C 10220 | - | waits for the history answer | - | 10:19 | MS-31 |
| 162 | 10:22:00.2 | M5 10:20 C 10220 | - | waits for the history answer | - | 10:19 | MS-31 |
| 163 | 10:22:00.3 | H1 10:00 C 10220 | - | waits for the history answer | - | 10:19 | MS-31 |
| 164 | 10:22:05.0 | M1 10:20 C 10210 (M1 2026-01-12T10:20 .. 10:21) | M3 10:18 @10:20 H 10210 (restored)<br>M5 10:20 @10:20 H 10210 (restored)<br>H1 10:00 @10:20 H 10210 (restored)<br>M3 10:21 @10:21 H 10220 (real)<br>M5 10:20 @10:21 H 10220 (real)<br>H1 10:00 @10:21 H 10220 (real) | - | - | 10:21 | MS-32, MS-33 |
| 196 | 10:26:25.2 | M5 10:25 C 10260 | M5 10:25 @10:25 H 10260 (restored)<br>M5 10:25 @10:25 H 10264 (real after restored) | - | - | 10:25 | MS-35 row 1/2 |
| 216 | 10:29:00.0 | M1 10:28 C 10290 | M5 10:25 @10:28 H 10285 (restored) | - | - | 10:27 | MS-32, MS-33 |
| 219 | 10:29:25.2 | M5 10:25 C 10285 | M5 10:25 @10:28 H 10290 (restored)<br>M5 10:25 @10:28 H 10292 (real after restored) | - | - | 10:28 | MS-35 row 1/2 |
| 239 | 10:32:00.0 | M1 10:31 C 10320 | M5 10:30 @10:31 H 10315 (restored) | - | - | 10:30 | MS-32, MS-33 |
| 243 | 10:32:10.2 | M5 10:30 C 10315 | - | skip M5 10:31: the real version of a later minute was already processed | - | 10:31 | MS-35 |
| 255 | 10:33:55.2 | M5 10:30 C 10335 | M5 10:30 @10:33 H 10335 (restored) | skip M5 10:33: late version does not extend the candle | - | 10:33 | MS-35 |

## Switch OFF (`expected-switch-off.json`)

With the switch off the late versions of S3 (step 196), S4 and S6 are skipped; the recovery of S1, S2 and S5 is unchanged. Skipped rows:

| step | version | reason |
| --- | --- | --- |
| 196 | M5 10:25 | late version switched off |
| 219 | M5 10:28 | late version switched off |
| 243 | M5 10:31 | the real version of a later minute was already processed |
| 255 | M5 10:33 | late version switched off |

## Completeness (MS-36), end of the stream

Per minute and timeframe: what the markup took (`real`, `restored`, `real after restored`, `nothing to restore`); see `completeness` in `expected.json`.
Markup changes: the only changes are the first high of M3 and M5 in the fall (steps 297, 298); the late and restored versions
raise no change of their own.
