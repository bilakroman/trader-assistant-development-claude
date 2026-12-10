# Set 01-first-trend-down: first trend down

H1, EURUSD; prices named by pips above 1.08000. Path of the price: 50 -> 80 -> 55 (high 80) -> 40 -> 65 (low 40) -> 75 -> 50 (high 75) -> 38: the low 40 is erased: first trend down, external 38, the high 75 the fall started from is the initial internal (pair 75 opened). Down to 30 -> 55 (low 30) -> 32 (high 55) -> 22 (low 30 erased) -> 15 -> 40 (low 15) -> 58: the high 55 is erased against the trend: candidate; it follows to 62 -> 40 (high 62) -> 15: the external 15 is touched: pair 75 / 15 closed, the candidate 62 becomes the internal (pair 62 opened). Down to 10 (the touched low 15 becomes a cross) -> 35 (low 10).

Thresholds: H1 0.00200 (ATR(14) of the last 14 closed H1 candles of the set = 0.00132 (mean true range of all 24 candles 0.00136); threshold = about 1.5 x ATR (MS-20, MS-21), rounded).

Steps: 95; changes: 40.

![H1 chart](chart.svg)


## Step -> changes

Version = the cumulative candle as delivered (open / high / low / close). Steps not listed bring no change (no new price, or a new price that moves only the current extremum).

| step | TF | candle | minute | version O / H / L / C | changes (rule) |
| --- | --- | --- | --- | --- | --- |
| 14 | H1 | 01-08T03:00 | 03:20 | 1.08650 / 1.08650 / 1.08600 / 1.08600 | level_fixed high 1.08800 @02:00 (MS-9, MS-10) |
| 24 | H1 | 01-08T05:00 | 05:59 | 1.08450 / 1.08600 / 1.08450 / 1.08600 closed | level_fixed low 1.08400 @04:39 (MS-9, MS-10) |
| 34 | H1 | 01-08T08:00 | 08:20 | 1.08600 / 1.08600 / 1.08550 / 1.08550 | level_fixed high 1.08750 @07:00 (MS-9, MS-10) |
| 38 | H1 | 01-08T09:00 | 09:20 | 1.08450 / 1.08450 / 1.08400 / 1.08400 | level_erased low 1.08400 (@04:39) touch (MS-7, MS-8)<br>trend_set down (MS-12)<br>external_moved 1.08400 @09:20 (MS-12)<br>internal_fixed 1.08750 @07:00 (MS-12)<br>pair_opened 1.08750 (MS-17) |
| 39 | H1 | 01-08T09:00 | 09:39 | 1.08450 / 1.08450 / 1.08380 / 1.08380 | erase_kind_changed low 1.08400 (@04:39) cross (MS-8)<br>external_moved 1.08380 @09:39 (MS-13) |
| 40 | H1 | 01-08T09:00 | 09:59 | 1.08450 / 1.08450 / 1.08330 / 1.08330 closed | external_moved 1.08330 @09:59 (MS-13) |
| 41 | H1 | 01-08T10:00 | 10:00 | 1.08330 / 1.08330 / 1.08330 / 1.08330 | external_moved 1.08330 @10:00 (MS-13) |
| 42 | H1 | 01-08T10:00 | 10:20 | 1.08330 / 1.08330 / 1.08300 / 1.08300 | external_moved 1.08300 @10:20 (MS-13) |
| 47 | H1 | 01-08T11:00 | 11:39 | 1.08400 / 1.08500 / 1.08400 / 1.08500 | level_fixed low 1.08300 @10:20 (MS-9, MS-10) |
| 54 | H1 | 01-08T13:00 | 13:20 | 1.08400 / 1.08400 / 1.08350 / 1.08350 | level_fixed high 1.08550 @12:00 (MS-9, MS-10) |
| 56 | H1 | 01-08T13:00 | 13:59 | 1.08400 / 1.08400 / 1.08270 / 1.08270 closed | level_erased low 1.08300 (@10:20) cross (MS-7, MS-8)<br>external_moved 1.08270 @13:59 (MS-13) |
| 57 | H1 | 01-08T14:00 | 14:00 | 1.08270 / 1.08270 / 1.08270 / 1.08270 | external_moved 1.08270 @14:00 (MS-13) |
| 58 | H1 | 01-08T14:00 | 14:20 | 1.08270 / 1.08270 / 1.08220 / 1.08220 | external_moved 1.08220 @14:20 (MS-13) |
| 59 | H1 | 01-08T14:00 | 14:39 | 1.08270 / 1.08270 / 1.08170 / 1.08170 | external_moved 1.08170 @14:39 (MS-13) |
| 60 | H1 | 01-08T14:00 | 14:59 | 1.08270 / 1.08270 / 1.08150 / 1.08150 closed | external_moved 1.08150 @14:59 (MS-13) |
| 61 | H1 | 01-08T15:00 | 15:00 | 1.08150 / 1.08150 / 1.08150 / 1.08150 | external_moved 1.08150 @15:00 (MS-13) |
| 66 | H1 | 01-08T16:00 | 16:20 | 1.08300 / 1.08350 / 1.08300 / 1.08350 | level_fixed low 1.08150 @15:00 (MS-9, MS-10) |
| 71 | H1 | 01-08T17:00 | 17:39 | 1.08450 / 1.08550 / 1.08450 / 1.08550 | level_erased high 1.08550 (@12:00) touch (MS-7, MS-8)<br>candidate_moved 1.08550 @17:39 (MS-14) |
| 72 | H1 | 01-08T17:00 | 17:59 | 1.08450 / 1.08580 / 1.08450 / 1.08580 closed | erase_kind_changed high 1.08550 (@12:00) cross (MS-8)<br>candidate_moved 1.08580 @17:59 (MS-14) |
| 73 | H1 | 01-08T18:00 | 18:00 | 1.08580 / 1.08580 / 1.08580 / 1.08580 | candidate_moved 1.08580 @18:00 (MS-14) |
| 74 | H1 | 01-08T18:00 | 18:20 | 1.08580 / 1.08620 / 1.08580 / 1.08620 | candidate_moved 1.08620 @18:20 (MS-14) |
| 79 | H1 | 01-08T19:00 | 19:39 | 1.08520 / 1.08520 / 1.08420 / 1.08420 | level_fixed high 1.08620 @18:20 (MS-9, MS-10) |
| 87 | H1 | 01-08T21:00 | 21:39 | 1.08250 / 1.08250 / 1.08150 / 1.08150 | level_erased low 1.08150 (@15:00) touch (MS-7, MS-8)<br>pair_closed 1.08750 / 1.08150 (MS-17, MS-18)<br>internal_fixed 1.08620 @18:20 (MS-15)<br>pair_opened 1.08620 (MS-17)<br>candidate_reset (MS-15)<br>external_moved 1.08150 @21:39 (MS-15) |
| 88 | H1 | 01-08T21:00 | 21:59 | 1.08250 / 1.08250 / 1.08100 / 1.08100 closed | erase_kind_changed low 1.08150 (@15:00) cross (MS-8)<br>external_moved 1.08100 @21:59 (MS-13) |
| 89 | H1 | 01-08T22:00 | 22:00 | 1.08100 / 1.08100 / 1.08100 / 1.08100 | external_moved 1.08100 @22:00 (MS-13) |
| 94 | H1 | 01-08T23:00 | 23:30 | 1.08250 / 1.08300 / 1.08250 / 1.08300 | level_fixed low 1.08100 @22:00 (MS-9, MS-10) |

## Final state

**H1**: trend down; external 1.08100; internal 1.08620; candidate None.

- live highs (nearest first): 1.08620 @01-08T18:20, 1.08750 @01-08T07:00, 1.08800 @01-08T02:00
- live lows (nearest first): 1.08100 @01-08T22:00
- erased: low 1.08400 cross, low 1.08300 cross, high 1.08550 cross, low 1.08150 cross
- pairs: 1.08750 / 1.08150 (closed), 1.08620 / - (open)
