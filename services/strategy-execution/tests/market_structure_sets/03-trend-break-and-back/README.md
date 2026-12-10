# Set 03-trend-break-and-back: trend break and back, pairs after a break

H1, EURUSD; prices named by pips above 1.08000. The start is set 1 (first trend down, internal 75, then the candidate 62 becomes the internal, external 15 -> 10). Then: up to 62 exactly: the internal is touched, the trend does not break (the touch erases the high 62, which makes a candidate) -> 40 (high 62 fixed again) -> 66: strictly above the internal 62: trend break H1 up: pair 62 / 10 closed (the '830 / 320' of MS-17), 10 is the internal of the up trend. Up to 90 -> 65 (high 90) -> 38 (low 40 erased: candidate) -> 60 (low 38) -> 90: the external is touched: pair 10 / 90 closed (the '320 / 900'), internal 38. Up to 95 -> 70 (high 95) -> 37: strictly below the internal 38: trend break H1 back down: pair 38 / 95 closed, 95 is the internal.

Thresholds: H1 0.00200 (ATR(14) of the last 14 closed H1 candles of the set = 0.00128 (mean true range of all 44 candles 0.00133); threshold = about 1.5 x ATR (MS-20, MS-21), rounded).

Steps: 175; changes: 83.

![H1 chart](chart.svg)


## Step -> changes

Version = the cumulative candle as delivered (open / high / low / close). Steps not listed bring no change (no new price, or a new price that moves only the current extremum).

| step | TF | candle | minute | version O / H / L / C | changes (rule) |
| --- | --- | --- | --- | --- | --- |
| 14 | H1 | 01-12T03:00 | 03:20 | 1.08650 / 1.08650 / 1.08600 / 1.08600 | level_fixed high 1.08800 @02:00 (MS-9, MS-10) |
| 24 | H1 | 01-12T05:00 | 05:59 | 1.08450 / 1.08600 / 1.08450 / 1.08600 closed | level_fixed low 1.08400 @04:39 (MS-9, MS-10) |
| 34 | H1 | 01-12T08:00 | 08:20 | 1.08600 / 1.08600 / 1.08550 / 1.08550 | level_fixed high 1.08750 @07:00 (MS-9, MS-10) |
| 38 | H1 | 01-12T09:00 | 09:20 | 1.08450 / 1.08450 / 1.08400 / 1.08400 | level_erased low 1.08400 (@04:39) touch (MS-7, MS-8)<br>trend_set down (MS-12)<br>external_moved 1.08400 @09:20 (MS-12)<br>internal_fixed 1.08750 @07:00 (MS-12)<br>pair_opened 1.08750 (MS-17) |
| 39 | H1 | 01-12T09:00 | 09:39 | 1.08450 / 1.08450 / 1.08380 / 1.08380 | erase_kind_changed low 1.08400 (@04:39) cross (MS-8)<br>external_moved 1.08380 @09:39 (MS-13) |
| 40 | H1 | 01-12T09:00 | 09:59 | 1.08450 / 1.08450 / 1.08330 / 1.08330 closed | external_moved 1.08330 @09:59 (MS-13) |
| 41 | H1 | 01-12T10:00 | 10:00 | 1.08330 / 1.08330 / 1.08330 / 1.08330 | external_moved 1.08330 @10:00 (MS-13) |
| 42 | H1 | 01-12T10:00 | 10:20 | 1.08330 / 1.08330 / 1.08300 / 1.08300 | external_moved 1.08300 @10:20 (MS-13) |
| 47 | H1 | 01-12T11:00 | 11:39 | 1.08400 / 1.08500 / 1.08400 / 1.08500 | level_fixed low 1.08300 @10:20 (MS-9, MS-10) |
| 54 | H1 | 01-12T13:00 | 13:20 | 1.08400 / 1.08400 / 1.08350 / 1.08350 | level_fixed high 1.08550 @12:00 (MS-9, MS-10) |
| 56 | H1 | 01-12T13:00 | 13:59 | 1.08400 / 1.08400 / 1.08270 / 1.08270 closed | level_erased low 1.08300 (@10:20) cross (MS-7, MS-8)<br>external_moved 1.08270 @13:59 (MS-13) |
| 57 | H1 | 01-12T14:00 | 14:00 | 1.08270 / 1.08270 / 1.08270 / 1.08270 | external_moved 1.08270 @14:00 (MS-13) |
| 58 | H1 | 01-12T14:00 | 14:20 | 1.08270 / 1.08270 / 1.08220 / 1.08220 | external_moved 1.08220 @14:20 (MS-13) |
| 59 | H1 | 01-12T14:00 | 14:39 | 1.08270 / 1.08270 / 1.08170 / 1.08170 | external_moved 1.08170 @14:39 (MS-13) |
| 60 | H1 | 01-12T14:00 | 14:59 | 1.08270 / 1.08270 / 1.08150 / 1.08150 closed | external_moved 1.08150 @14:59 (MS-13) |
| 61 | H1 | 01-12T15:00 | 15:00 | 1.08150 / 1.08150 / 1.08150 / 1.08150 | external_moved 1.08150 @15:00 (MS-13) |
| 66 | H1 | 01-12T16:00 | 16:20 | 1.08300 / 1.08350 / 1.08300 / 1.08350 | level_fixed low 1.08150 @15:00 (MS-9, MS-10) |
| 71 | H1 | 01-12T17:00 | 17:39 | 1.08450 / 1.08550 / 1.08450 / 1.08550 | level_erased high 1.08550 (@12:00) touch (MS-7, MS-8)<br>candidate_moved 1.08550 @17:39 (MS-14) |
| 72 | H1 | 01-12T17:00 | 17:59 | 1.08450 / 1.08580 / 1.08450 / 1.08580 closed | erase_kind_changed high 1.08550 (@12:00) cross (MS-8)<br>candidate_moved 1.08580 @17:59 (MS-14) |
| 73 | H1 | 01-12T18:00 | 18:00 | 1.08580 / 1.08580 / 1.08580 / 1.08580 | candidate_moved 1.08580 @18:00 (MS-14) |
| 74 | H1 | 01-12T18:00 | 18:20 | 1.08580 / 1.08620 / 1.08580 / 1.08620 | candidate_moved 1.08620 @18:20 (MS-14) |
| 79 | H1 | 01-12T19:00 | 19:39 | 1.08520 / 1.08520 / 1.08420 / 1.08420 | level_fixed high 1.08620 @18:20 (MS-9, MS-10) |
| 87 | H1 | 01-12T21:00 | 21:39 | 1.08250 / 1.08250 / 1.08150 / 1.08150 | level_erased low 1.08150 (@15:00) touch (MS-7, MS-8)<br>pair_closed 1.08750 / 1.08150 (MS-17, MS-18)<br>internal_fixed 1.08620 @18:20 (MS-15)<br>pair_opened 1.08620 (MS-17)<br>candidate_reset (MS-15)<br>external_moved 1.08150 @21:39 (MS-15) |
| 88 | H1 | 01-12T21:00 | 21:59 | 1.08250 / 1.08250 / 1.08100 / 1.08100 closed | erase_kind_changed low 1.08150 (@15:00) cross (MS-8)<br>external_moved 1.08100 @21:59 (MS-13) |
| 89 | H1 | 01-12T22:00 | 22:00 | 1.08100 / 1.08100 / 1.08100 / 1.08100 | external_moved 1.08100 @22:00 (MS-13) |
| 94 | H1 | 01-12T23:00 | 23:20 | 1.08250 / 1.08300 / 1.08250 / 1.08300 | level_fixed low 1.08100 @22:00 (MS-9, MS-10) |
| 103 | H1 | 01-13T01:00 | 01:39 | 1.08550 / 1.08620 / 1.08550 / 1.08620 | level_erased high 1.08620 (@18:20) touch (MS-7, MS-8)<br>candidate_moved 1.08620 @01:39 (MS-14) |
| 108 | H1 | 01-13T02:00 | 02:59 | 1.08570 / 1.08570 / 1.08420 / 1.08420 closed | level_fixed high 1.08620 @01:39 (MS-9, MS-10) |
| 115 | H1 | 01-13T04:00 | 04:39 | 1.08500 / 1.08600 / 1.08500 / 1.08600 | level_fixed low 1.08400 @03:20 (MS-9, MS-10) |
| 116 | H1 | 01-13T04:00 | 04:59 | 1.08500 / 1.08650 / 1.08500 / 1.08650 closed | level_erased high 1.08620 (@01:39) cross (MS-7, MS-8)<br>trend_break up (MS-16)<br>pair_closed 1.08620 / 1.08100 (MS-17, MS-18)<br>internal_fixed 1.08100 @22:00 (MS-16)<br>pair_opened 1.08100 (MS-17)<br>candidate_reset (MS-16)<br>external_moved 1.08650 @04:59 (MS-16) |
| 117 | H1 | 01-13T05:00 | 05:00 | 1.08650 / 1.08650 / 1.08650 / 1.08650 | external_moved 1.08650 @05:00 (MS-13) |
| 118 | H1 | 01-13T05:00 | 05:20 | 1.08650 / 1.08660 / 1.08650 / 1.08660 | external_moved 1.08660 @05:20 (MS-13) |
| 119 | H1 | 01-13T05:00 | 05:39 | 1.08650 / 1.08710 / 1.08650 / 1.08710 | external_moved 1.08710 @05:39 (MS-13) |
| 120 | H1 | 01-13T05:00 | 05:59 | 1.08650 / 1.08760 / 1.08650 / 1.08760 closed | level_erased high 1.08750 (@07:00) cross (MS-7, MS-8)<br>external_moved 1.08760 @05:59 (MS-13) |
| 121 | H1 | 01-13T06:00 | 06:00 | 1.08760 / 1.08760 / 1.08760 / 1.08760 | external_moved 1.08760 @06:00 (MS-13) |
| 122 | H1 | 01-13T06:00 | 06:20 | 1.08760 / 1.08810 / 1.08760 / 1.08810 | level_erased high 1.08800 (@02:00) cross (MS-7, MS-8)<br>external_moved 1.08810 @06:20 (MS-13) |
| 123 | H1 | 01-13T06:00 | 06:39 | 1.08760 / 1.08860 / 1.08760 / 1.08860 | external_moved 1.08860 @06:39 (MS-13) |
| 124 | H1 | 01-13T06:00 | 06:59 | 1.08760 / 1.08900 / 1.08760 / 1.08900 closed | external_moved 1.08900 @06:59 (MS-13) |
| 125 | H1 | 01-13T07:00 | 07:00 | 1.08900 / 1.08900 / 1.08900 / 1.08900 | external_moved 1.08900 @07:00 (MS-13) |
| 130 | H1 | 01-13T08:00 | 08:20 | 1.08750 / 1.08750 / 1.08700 / 1.08700 | level_fixed high 1.08900 @07:00 (MS-9, MS-10) |
| 138 | H1 | 01-13T10:00 | 10:20 | 1.08450 / 1.08450 / 1.08400 / 1.08400 | level_erased low 1.08400 (@03:20) touch (MS-7, MS-8)<br>candidate_moved 1.08400 @10:20 (MS-14) |
| 139 | H1 | 01-13T10:00 | 10:39 | 1.08450 / 1.08450 / 1.08380 / 1.08380 | erase_kind_changed low 1.08400 (@03:20) cross (MS-8)<br>candidate_moved 1.08380 @10:39 (MS-14) |
| 144 | H1 | 01-13T11:00 | 11:59 | 1.08430 / 1.08580 / 1.08430 / 1.08580 closed | level_fixed low 1.08380 @10:39 (MS-9, MS-10) |
| 154 | H1 | 01-13T14:00 | 14:20 | 1.08850 / 1.08900 / 1.08850 / 1.08900 | level_erased high 1.08900 (@07:00) touch (MS-7, MS-8)<br>pair_closed 1.08100 / 1.08900 (MS-17, MS-18)<br>internal_fixed 1.08380 @10:39 (MS-15)<br>pair_opened 1.08380 (MS-17)<br>candidate_reset (MS-15)<br>external_moved 1.08900 @14:20 (MS-15) |
| 155 | H1 | 01-13T14:00 | 14:39 | 1.08850 / 1.08950 / 1.08850 / 1.08950 | erase_kind_changed high 1.08900 (@07:00) cross (MS-8)<br>external_moved 1.08950 @14:39 (MS-13) |
| 160 | H1 | 01-13T15:00 | 15:59 | 1.08900 / 1.08900 / 1.08750 / 1.08750 closed | level_fixed high 1.08950 @14:39 (MS-9, MS-10) |
| 171 | H1 | 01-13T18:00 | 18:39 | 1.08450 / 1.08450 / 1.08370 / 1.08370 | level_erased low 1.08380 (@10:39) cross (MS-7, MS-8)<br>trend_break down (MS-16)<br>pair_closed 1.08380 / 1.08950 (MS-17, MS-18)<br>internal_fixed 1.08950 @14:39 (MS-16)<br>pair_opened 1.08950 (MS-17)<br>external_moved 1.08370 @18:39 (MS-16) |

## Final state

**H1**: trend down; external 1.08370; internal 1.08950; candidate None.

- live highs (nearest first): 1.08950 @01-13T14:39
- live lows (nearest first): 1.08100 @01-12T22:00
- erased: high 1.08800 cross, low 1.08400 cross, high 1.08750 cross, low 1.08300 cross, high 1.08550 cross, low 1.08150 cross, high 1.08620 touch, high 1.08620 cross, low 1.08400 cross, high 1.08900 cross, low 1.08380 cross
- pairs: 1.08750 / 1.08150 (closed), 1.08620 / 1.08100 (closed), 1.08100 / 1.08900 (closed), 1.08380 / 1.08950 (closed), 1.08950 / - (open)
