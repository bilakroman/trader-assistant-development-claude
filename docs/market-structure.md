# The market structure module

Goes to `/docs/market-structure.md` of the development repository. Protected.

This is the English statement of the requirements of the module «Структура рынка» (code name
`market-structure`), iteration 7; iteration 9 adds "Marker appearance" and writes down the owner's rulings of
2026-12-10 (MS-9, MS-11, MS-41). Its sources, in the documentation repository, in Russian:
`docs/04-strategy/levels-and-liquidity/clarifications.md` (the owner's clarifications, the main source),
`levels-and-liquidity.md` (the original description, where the clarifications do not change it) and
`test-context.md` (the synthetic sets). Where this file and those disagree, the clarifications win and the
difference is a change request. The prototype `levels.py` is the original implementation, **not a reference**:
the expected markup of a set is derived from the rules below, never from the prototype's output.

Requirements are numbered `MS-<n>` so that the plan of the lead can trace each one.

## Purpose

- MS-1. The module marks the structure of the market for the instrument of a run, online, as candle versions
  arrive: the swing highs and lows that price has not yet touched (levels), what each move erased, the trend,
  the external and the internal liquidity, the pairs of internal and external liquidity.
- MS-2. It produces **events for the chart** (text markers now; lines later, not in this iteration) and keeps
  its data for other modules of the strategy (the use of the data by other modules is discussed later; the
  module only keeps it accessible inside the strategy). It produces **no entry signals** (`BUY`, `SELL`).
- MS-3. It marks the timeframes **H1, M5 and M3**, each independently of the others. The same price may make
  levels on several timeframes; that is expected, and the value of one level may differ between timeframes.
- MS-4. The strategy that runs the module has the main timeframe **M1** and the extra timeframes M3, M5, H1. M1
  is not marked; it is the clock of the events (MS-40) and the source for recovery (MS-31).

## Levels (per timeframe)

State of a timeframe: the reversal threshold; the stack of live highs and the stack of live lows (top = nearest
to price); the search direction (up: looking for a high; down: looking for a low); the current extremum (not
yet fixed); the buffers of levels erased by the move up and by the move down; the high and low seen of the
current candle; the history of every fixed extremum.

- MS-5. **New prices of a version.** A version with a new `open_time` opens a new candle and resets the seen
  high and low. Only an extension of the candle is a new price: a high above the seen high or a low below the
  seen low. If both sides extended in one version, the side farther from `close` goes first. Each new price is
  processed by MS-6 .. MS-8 in turn. Repeated versions of one candle are safe: each touch counts once.
- MS-6. **A version older than the current candle is dropped** (the prototype took it for a new candle; that is
  a defect to fix).
- MS-7. **Erasing.** While price >= the nearest live high: pop it, record the time of erasing, put it in the
  buffer "erased by the move up". While price <= the nearest live low: the same with the buffer "erased by the
  move down". The list of the levels erased at this price goes to the liquidity (MS-12). No tolerance of a touch.
- MS-8. **Kind of erasing.** Each erased level carries how it was erased: **touch** (price reached the level and
  no further) or **cross** (price went beyond it). A touch turns into a cross when price goes further. The mark
  stays a touch if, after the erasing, price rolled back and fixed a new level on the same side; the mark of the
  old level is final once a new level of the same side is fixed. When price later erases the new level, its
  kind is decided afresh, for the new level.
- MS-9. **Current extremum.** Direction up: price >= extremum moves the extremum (its time moves too, also when
  the next candle opens exactly at its price); price below the extremum by the threshold or more fixes the high,
  the direction becomes down and the current price is the new candidate low. Direction down: mirrored.
  At an equal price the minute of the extremum moves to the later one (ruling of 2026-12-10).
- MS-10. **Fixing.** The extremum takes the buffer of its side (what old levels it erased), the buffer is
  cleared, the extremum goes on top of its stack and into the history.
- MS-11. (Ruling of 2026-12-10: it follows from MS-5 and MS-9. A move that brings no new price of the candle
  changes nothing; a new price below the current high by the threshold or more fixes it, also inside the same
  candle.) **Moves inside a candle are not a rollback of its timeframe.** If price came back up within the current
  candle or the next one, the current high only rises (mirrored for a low).

## Liquidity and trend (per timeframe)

Called on every new price after MS-7 and MS-9, with the list of erased levels. Described for a down trend; the
up trend is mirrored.

- MS-12. **First trend.** Until a trend is known there is no liquidity. The first erased level sets the trend: a
  low erased -> down, a high erased -> up. The external liquidity is the current price. **The opposite extremum —
  the one the move that set the trend started from, not the most extreme of the history — becomes the internal
  liquidity** (missing in the prototype).
- MS-13. **External liquidity** is the extreme price of the trend. It moves only when the trend extreme is
  renewed (down trend: only down) and stands during a rollback.
- MS-14. **Candidate for the internal liquidity**: appears when a rollback erases a level against the trend
  (down trend: a high); the candidate is the current price. It follows the rollback (down trend: only up) and
  stands when price turns back.
- MS-15. **Fixing the internal liquidity**: price touches the external liquidity -> the candidate becomes the
  internal liquidity; the external moves with price again. The former internal liquidity stops being current and
  stays only among the remembered levels.
- MS-16. **Trend break** («слом тренда», always named with its timeframe, e.g. "trend break H1"): price goes
  **strictly** beyond the internal liquidity (down trend: above it). A touch exactly at its price does not break
  the trend. On a break: the old external liquidity becomes the internal liquidity of the new trend, the
  candidate is reset, the external starts moving with price in the new direction. The trend may break back and
  forth quickly; there is no other protection. Erasing lows in a rise is **not** a trend break: it only creates
  a candidate (this replaces a sentence of section 3 of the original description).
- MS-17. **Pairs.** An internal liquidity makes a pair with the external liquidity **formed after it** (formed:
  when the rollback from it starts). This replaces item 6 of section 4 of the original description ("the external
  whose touch fixed it"). Pairs are stored **explicitly** (an internal and its external as one record), not by
  matching the indexes of two lists. On a trend break the former external **closes** the pair of the previous
  internal and **at the same time** becomes the internal of the new trend. Example: down trend, internal 830,
  external 320; price goes above 830 -> the pair "830 / 320" closes; 320, as the internal of the up trend, makes
  a pair with the next external (for example "320 / 900"). Only the last role of a level matters to build the
  structure: the former external is remembered as an internal only.
- MS-18. **Closed pairs.** A pair is closed when its external is final (the next internal is fixed, or the trend
  breaks). Every count of "the last N pairs" (MS-24, MS-27) counts **closed pairs only**: the external of an
  open pair may still move.
- MS-19. The direction of the trend matters to the strategy on every working timeframe; how much it matters
  depends on the timeframe (used by later modules).

## Threshold

- MS-20. The reversal threshold is computed per timeframe (H1, M5, M3): 1.5-3 x ATR of its own timeframe; it is
  updated only when a new candle of that timeframe opens.
- MS-21. Starting values (agreed as a starting point): ATR period 14, closed candles of the same timeframe only;
  multiplier 1.5 on every timeframe; the period and the multiplier are settings per timeframe.
- MS-22. The data for the first computation are taken by a history request. If there are fewer candles than
  needed, the module waits until they accumulate from the live data and does not start the markup until then.
- MS-23. Check of the choice: at least 3-5 candles per fixation. The multiplier is tuned later by runs over the
  history (this iteration gives the data, AC-I7-18; it does not decide).

## Start, warm-up, storage

- MS-24. **Depth of the warm-up.** H1: the month before the moment the analysis starts. M5 and M3: the data of
  the last **two closed** pairs of H1: from the time of the earliest level of those two pairs up to the start of
  the analysis. If H1 has fewer than two closed pairs in the month, M5 and M3 warm up on the whole month. Order:
  H1 first, then M5 and M3 by its pairs. The first price of the history is used as in the prototype (a false
  first trend is corrected by the real move; that is why a month is taken).
- MS-25. A new run is a new warm-up.
- MS-26. **State shown after the warm-up** (owner, 2026-12-09): at the end of the warm-up the module emits
  `create` events for what it keeps at that moment: the levels with their marks, the liquidity, the trend, with
  the time of the minute of each extremum. The history of the changes during the warm-up is not emitted.
- MS-27. **Storage.** H1: the stacks and the history are kept whole (for now). M5 and M3: only for the last
  **4 closed** pairs of H1.
- MS-28. **Saved run.** The levels are a result of the strategy like the signals: they are saved (as events),
  and a saved run is shown from the saved events, not recomputed.

## Input, synchronization, recovery

- MS-29. The current price comes from M1 candles (a bid price later, not in this iteration). The candles of the
  higher timeframes come ready from `market-data`; the strategy does not build them in normal work.
- MS-30. The markup receives **every version** of a candle: the updates (every minute) and the close. In a replay
  of the history M1 comes as one closed version (`streams.md`, rule 8): no reaction inside the minute.
- MS-31. **Synchronized timeframes.** The markups of all timeframes reflect one moment of the market; while a gap
  is not recovered, other modules do not get a state past that moment.
- MS-32. **Recovery.** A missed candle (version) is rebuilt from the candles of a lower timeframe and taken into
  the markup (H1 from M5; M5 and M3 from M1, because M3 cannot be built from M5; so M1 is received even though it
  is not marked). If there are no lower candles (weekends, minutes without trades) there is nothing to recover.
  If lower candles are missing because of a loss in the stream, they are requested from the history of
  `market-data`.
- MS-33. **Deadline of a version**: 2/3 of the interval between versions after the moment the version was due
  (in real time: the 40th second of the next minute). A setting of the strategy. Recovery and recomputation fit
  in the window before the next version.
- MS-34. **Log of history requests**: every request to the history is logged with: the time of the request; the
  period from-to; instrument and timeframe; the reason (candle or version did not arrive); the result (complete,
  partial, no data). The requests of the warm-up are marked apart. The recovery is part of the strategy for now,
  built so that it can move into a service used according to the strategy's settings.
- MS-35. **Late version** (example: version 10:15 arrives after its deadline):

  | Processed after it | Extends the candle? | Action |
  | --- | --- | --- |
  | nothing | yes | process the new prices |
  | the restored version 10:16 | yes | process the new prices and recompute 10:16 from the lower candles; if the recomputed one goes beyond the bounds, process it too |
  | the real version 10:16 | any | skip |
  | any state | no | skip |

  The markup is never rolled back because of a late price. The processing of late versions has its own switch;
  with it off, the recovery of gaps still works.
- MS-36. **Completeness control** remembers whether the real version or a restored one was processed.
- MS-37. **History during a replay**: the ordinary candle request of `market-data` gives only what was published,
  without the period before the start of the replay. The warm-up in replay mode uses the internal request of
  imported candles (`GET /internal/v1/imported-candles`, up to 5000 candles per call, replay mode only).

## Events

- MS-38. The module emits `MARKER` events with `details.marker_id` and `details.marker_action` (contract set
  1.4.0, `streams.md` rule 6, `ws-protocol.md` "Marker actions"). `details.timeframe` is the timeframe of the
  markup (H1, M5, M3); the text names it too.
- MS-39. **Placement** (owner, 2026-12-09): the marker of a level is created with the time of the M1 candle of its
  extremum. A change (erasing; touch or cross) updates the text of that marker in place. A moving liquidity: the
  old marker is hidden and a new one is created at the new place.
- MS-40. `event_time` of every event is the `open_time` of the M1 candle to which the event relates (rule 5 of
  `strategy.events.v1`), possibly a candle still open. Example: a trend break of H1 seen on a version at 10:04
  gets 10:04.
- MS-41. **Hiding** (owner, 2026-12-09): an erased level stays on the chart with its mark (touch or cross). A
  marker is hidden when its level leaves the storage: the levels of M5 and M3 beyond the last 4 closed pairs of
  H1; the levels of H1 are not hidden.
  The markers of the internal liquidity of M5 and M3 pairs that leave the storage are hidden with them (ruling
  of 2026-12-10).
- MS-42. The events cover: fixed levels and their erasing with its kind; the external and the internal
  liquidity and the candidate; the trend and its breaks with the timeframe. The exact texts are the lead's
  choice, kept short (the label of a marker is shown on the chart), and listed in the report.

## Marker appearance (iteration 9)

Owner, 2026-12-14. The fields are `details.marker_*` of the contracts (`ws-protocol.md`, "Marker
presentation").

- MS-43. Every `create` of the module carries the fields of its row. `marker_text` is not sent: the labels are
  the symbols, and the description of the marker is `content.text` alone (the tooltip).

  | Marker | `marker_symbol` | `marker_position` | `marker_color` | `marker_group` |
  | --- | --- | --- | --- | --- |
  | level, high | `▽` (U+25BD) | `above` | `#1E88E5` | `levels.regular` |
  | level, low | `△` (U+25B3) | `below` | `#1E88E5` | `levels.regular` |
  | external liquidity, internal liquidity, candidate; at a high | `▽` | `above` | `#FB8C00` | `levels.liquidity` |
  | the same at a low | `△` | `below` | `#FB8C00` | `levels.liquidity` |
  | trend, trend break | `●` (U+25CF) | not sent | `#FDD835` | `trends` |

- MS-44. High or low of a liquidity marker: in a down trend the external liquidity is a low, the internal
  liquidity and the candidate are highs; in an up trend mirrored. An internal liquidity keeps the side it had
  when it was fixed.
- MS-45. An erased level (touch or cross) keeps its symbol, position, colour and group; only its description
  changes. The former internal liquidity stays on the chart as now, with the look of liquidity.
- MS-46. There is no marker for the current, not yet fixed extremum.
- MS-47. The descriptions (`content.text`), the marker ids, the actions and the moments of the events do not
  change.

## Deferred (not in iteration 7)

The link between levels of different timeframes; giving the markup to other modules by timeframe; the bid price;
the event structure beyond `marker_id` and `marker_action`; lines instead of markers.
