# Synthetic sets of the market structure module

Sets 1-6 and 10 of `test-context.md` (T-I7-03, AC-I7-05, AC-I7-06, NC-I7-02). The expected markups are derived
from the rules of `/docs/market-structure.md` (MS-n) and the "Readings decided" of the vocabulary of the markup
(`plans/briefs/T-I7-03-vocabulary.md`, items 1-13), step by step, never from the prototype. Each set is approved by
the owner before the module is checked on it.

| folder | checks |
| --- | --- |
| `01-first-trend-down` | first trend down, initial internal (MS-12), candidate (MS-14), fixing (MS-15), pairs (MS-17) |
| `02-first-trend-up` | set 1 mirrored |
| `03-trend-break-and-back` | touch of the internal does not break, strict move breaks, break back, pairs after a break (MS-16, MS-17) |
| `04-erasing` | touch, touch -> cross, final mark, new level erased afresh (MS-8), gap over several levels (MS-7) |
| `05-moves-inside-candle` | moves inside a candle (MS-11), both sides in one version, repeats (MS-5), older version dropped (MS-6) |
| `06-original-scheme` | the 126 candles of the original scheme as versions; what the initial internal changes |
| `10-storage-and-events` | H1, M5, M3 together; storage of M5 and M3 for the last 4 closed H1 pairs; marker events (MS-27, MS-38 .. MS-42) |

## Files of a set

- `candles.csv`: one row per candle version, in the order of delivery:
  `step,timeframe,open_time,minute,open,high,low,close,is_closed`. `minute` is the `open_time` of the M1 candle in
  which the version was produced (UTC, `YYYY-MM-DDTHH:MM`); the versions of a candle are cumulative (`open` fixed,
  `high` only rises, `low` only falls); a candle opens at the close of the previous one, except the gaps named in
  `set.json`.
- `set.json`: `id`, `title`, `checks` (with the MS-n), `instrument`, `timeframes`, `thresholds` per timeframe
  (`value`, `reason`), `digits`, the counts `steps` and `changes` (set 10: `events`), and where present `gaps` (an
  intended gap at that candle) and `out_of_order_steps` (a version older than the current candle, to be dropped).
- `expected.json`: `steps`, one entry per row of `candles.csv` with the ordered `changes` of that version in the
  vocabulary of the markup (set 10: also `events`, the marker events `marker_id`, `action`, `timeframe`, `minute`,
  `text`, and `storage_boundaries`); `final`, per timeframe: live highs and lows (nearest first), erased levels with
  their kind, trend, external, internal, candidate, pairs with `closed` (set 10: also `markers_shown`).
- `README.md` (for the owner): the path of the price, the thresholds, a chart (`chart*.svg`) and the table
  step -> changes with the rule that fires and the version on which it fires.

Prices are decimal strings with `digits` digits; a version without a new price, or older than the current candle,
has no change. The threshold of each set is fixed in `set.json` (the tests give it to the markup instead of the ATR
of MS-20, which set 9 checks).

`test_sets_data.py` checks the data only (format, cumulative versions, OHLC, the expected file matches the
versions); it does not import the module.
