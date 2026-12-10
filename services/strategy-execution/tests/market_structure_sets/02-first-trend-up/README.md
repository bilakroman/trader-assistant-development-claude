# Set 02-first-trend-up: first trend up (set 1 mirrored)

Set 1 mirrored around 1.08500 (price p of set 1 -> 2 x 1.08500 - p): H1, EURUSD; prices named by pips above 1.08000. Only the start differs: the search starts up and the first price is the first extremum (MS-24, start as in the prototype), so a first fall fixes the start price as a high; the set starts at 95, above the whole path, so that this high stays live and untouched. Path: 95 -> 20 (high 95) -> 45 (low 20) -> 60 -> 35 (high 60) -> 25 -> 50 (low 25) -> 62: the high 60 is erased: first trend up, external 62, the low 25 the rise started from is the initial internal. Up to 70 -> 45 (high 70) -> 68 (low 45) -> 78 -> 85 -> 60 (high 85) -> 42: the low 45 is erased against the trend: candidate; it follows to 38 -> 60 (low 38) -> 85: the external is touched: pair 25 / 85 closed, the candidate 38 becomes the internal. Up to 90 (the touched high 85 becomes a cross) -> 65 (high 90).

Thresholds: H1 0.00200 (ATR(14) of the last 14 closed H1 candles of the set = 0.00132 (mean true range of all 27 candles 0.00138); threshold = about 1.5 x ATR (MS-20, MS-21), rounded).

Steps: 107; changes: 41.

![H1 chart](chart.svg)


## Step -> changes

Version = the cumulative candle as delivered (open / high / low / close). Steps not listed bring no change (no new price, or a new price that moves only the current extremum).

| step | TF | candle | minute | version O / H / L / C | changes (rule) |
| --- | --- | --- | --- | --- | --- |
| 6 | H1 | 01-08T01:00 | 01:20 | 1.08800 / 1.08800 / 1.08750 / 1.08750 | level_fixed high 1.08950 @00:00 (MS-9, MS-10) |
| 26 | H1 | 01-08T06:00 | 06:20 | 1.08350 / 1.08400 / 1.08350 / 1.08400 | level_fixed low 1.08200 @05:00 (MS-9, MS-10) |
| 36 | H1 | 01-08T08:00 | 08:59 | 1.08550 / 1.08550 / 1.08400 / 1.08400 closed | level_fixed high 1.08600 @07:39 (MS-9, MS-10) |
| 46 | H1 | 01-08T11:00 | 11:20 | 1.08400 / 1.08450 / 1.08400 / 1.08450 | level_fixed low 1.08250 @10:00 (MS-9, MS-10) |
| 50 | H1 | 01-08T12:00 | 12:20 | 1.08550 / 1.08600 / 1.08550 / 1.08600 | level_erased high 1.08600 (@07:39) touch (MS-7, MS-8)<br>trend_set up (MS-12)<br>external_moved 1.08600 @12:20 (MS-12)<br>internal_fixed 1.08250 @10:00 (MS-12)<br>pair_opened 1.08250 (MS-17) |
| 51 | H1 | 01-08T12:00 | 12:39 | 1.08550 / 1.08620 / 1.08550 / 1.08620 | erase_kind_changed high 1.08600 (@07:39) cross (MS-8)<br>external_moved 1.08620 @12:39 (MS-13) |
| 52 | H1 | 01-08T12:00 | 12:59 | 1.08550 / 1.08670 / 1.08550 / 1.08670 closed | external_moved 1.08670 @12:59 (MS-13) |
| 53 | H1 | 01-08T13:00 | 13:00 | 1.08670 / 1.08670 / 1.08670 / 1.08670 | external_moved 1.08670 @13:00 (MS-13) |
| 54 | H1 | 01-08T13:00 | 13:20 | 1.08670 / 1.08700 / 1.08670 / 1.08700 | external_moved 1.08700 @13:20 (MS-13) |
| 59 | H1 | 01-08T14:00 | 14:39 | 1.08600 / 1.08600 / 1.08500 / 1.08500 | level_fixed high 1.08700 @13:20 (MS-9, MS-10) |
| 66 | H1 | 01-08T16:00 | 16:20 | 1.08600 / 1.08650 / 1.08600 / 1.08650 | level_fixed low 1.08450 @15:00 (MS-9, MS-10) |
| 68 | H1 | 01-08T16:00 | 16:59 | 1.08600 / 1.08730 / 1.08600 / 1.08730 closed | level_erased high 1.08700 (@13:20) cross (MS-7, MS-8)<br>external_moved 1.08730 @16:59 (MS-13) |
| 69 | H1 | 01-08T17:00 | 17:00 | 1.08730 / 1.08730 / 1.08730 / 1.08730 | external_moved 1.08730 @17:00 (MS-13) |
| 70 | H1 | 01-08T17:00 | 17:20 | 1.08730 / 1.08780 / 1.08730 / 1.08780 | external_moved 1.08780 @17:20 (MS-13) |
| 71 | H1 | 01-08T17:00 | 17:39 | 1.08730 / 1.08830 / 1.08730 / 1.08830 | external_moved 1.08830 @17:39 (MS-13) |
| 72 | H1 | 01-08T17:00 | 17:59 | 1.08730 / 1.08850 / 1.08730 / 1.08850 closed | external_moved 1.08850 @17:59 (MS-13) |
| 73 | H1 | 01-08T18:00 | 18:00 | 1.08850 / 1.08850 / 1.08850 / 1.08850 | external_moved 1.08850 @18:00 (MS-13) |
| 78 | H1 | 01-08T19:00 | 19:20 | 1.08700 / 1.08700 / 1.08650 / 1.08650 | level_fixed high 1.08850 @18:00 (MS-9, MS-10) |
| 83 | H1 | 01-08T20:00 | 20:39 | 1.08550 / 1.08550 / 1.08450 / 1.08450 | level_erased low 1.08450 (@15:00) touch (MS-7, MS-8)<br>candidate_moved 1.08450 @20:39 (MS-14) |
| 84 | H1 | 01-08T20:00 | 20:59 | 1.08550 / 1.08550 / 1.08420 / 1.08420 closed | erase_kind_changed low 1.08450 (@15:00) cross (MS-8)<br>candidate_moved 1.08420 @20:59 (MS-14) |
| 85 | H1 | 01-08T21:00 | 21:00 | 1.08420 / 1.08420 / 1.08420 / 1.08420 | candidate_moved 1.08420 @21:00 (MS-14) |
| 86 | H1 | 01-08T21:00 | 21:20 | 1.08420 / 1.08420 / 1.08380 / 1.08380 | candidate_moved 1.08380 @21:20 (MS-14) |
| 91 | H1 | 01-08T22:00 | 22:39 | 1.08480 / 1.08580 / 1.08480 / 1.08580 | level_fixed low 1.08380 @21:20 (MS-9, MS-10) |
| 99 | H1 | 01-09T00:00 | 00:39 | 1.08750 / 1.08850 / 1.08750 / 1.08850 | level_erased high 1.08850 (@18:00) touch (MS-7, MS-8)<br>pair_closed 1.08250 / 1.08850 (MS-17, MS-18)<br>internal_fixed 1.08380 @21:20 (MS-15)<br>pair_opened 1.08380 (MS-17)<br>candidate_reset (MS-15)<br>external_moved 1.08850 @00:39 (MS-15) |
| 100 | H1 | 01-09T00:00 | 00:59 | 1.08750 / 1.08900 / 1.08750 / 1.08900 closed | erase_kind_changed high 1.08850 (@18:00) cross (MS-8)<br>external_moved 1.08900 @00:59 (MS-13) |
| 101 | H1 | 01-09T01:00 | 01:00 | 1.08900 / 1.08900 / 1.08900 / 1.08900 | external_moved 1.08900 @01:00 (MS-13) |
| 106 | H1 | 01-09T02:00 | 02:30 | 1.08750 / 1.08750 / 1.08700 / 1.08700 | level_fixed high 1.08900 @01:00 (MS-9, MS-10) |

## Final state

**H1**: trend up; external 1.08900; internal 1.08380; candidate None.

- live highs (nearest first): 1.08900 @01-09T01:00, 1.08950 @01-08T00:00
- live lows (nearest first): 1.08380 @01-08T21:20, 1.08250 @01-08T10:00, 1.08200 @01-08T05:00
- erased: high 1.08600 cross, high 1.08700 cross, low 1.08450 cross, high 1.08850 cross
- pairs: 1.08250 / 1.08850 (closed), 1.08380 / - (open)
