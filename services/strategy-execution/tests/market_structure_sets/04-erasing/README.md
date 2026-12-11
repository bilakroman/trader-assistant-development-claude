# Set 04-erasing: erasing levels: touch, cross, final mark, new level afresh, gap

H1, EURUSD; prices are named by pips above 1.08000. The high 80 is touched (trend up starts), price rolls back and fixes a new high 80 at another minute: the first mark is final as a touch. The new high is touched, then crossed by 83: only its mark changes. A fall to 50 erases a low (candidate of the up trend); after a fixed high 72 the candle closes at 60 and the next candle opens with a gap at 86: the highs 72 and 83 are erased at one price, nearest first, and the external is touched (the candidate becomes the internal).

Thresholds: H1 0.00200 (ATR(14) of the last 14 closed H1 candles of the set = 0.00136 (mean true range of all 19 candles 0.00137); threshold = about 1.5 x ATR (MS-20, MS-21), rounded).

Steps: 75; changes: 31.

![H1 chart](chart.svg)


## Step -> changes

Version = the cumulative candle as delivered (open / high / low / close). Steps not listed bring no change (no new price, or a new price that moves only the current extremum).

| step | TF | candle | minute | version O / H / L / C | changes (rule) |
| --- | --- | --- | --- | --- | --- |
| 14 | H1 | 01-07T03:00 | 03:20 | 1.08650 / 1.08650 / 1.08600 / 1.08600 | level_fixed high 1.08800 @02:00 (MS-9, MS-10) |
| 24 | H1 | 01-07T05:00 | 05:59 | 1.08450 / 1.08600 / 1.08450 / 1.08600 closed | level_fixed low 1.08400 @04:39 (MS-9, MS-10) |
| 30 | H1 | 01-07T07:00 | 07:20 | 1.08750 / 1.08800 / 1.08750 / 1.08800 | level_erased high 1.08800 (@02:00) touch (MS-7, MS-8)<br>trend_set up (MS-12)<br>external_moved 1.08800 @07:20 (MS-12)<br>internal_fixed 1.08400 @04:39 (MS-12)<br>pair_opened 1.08400 (MS-17) |
| 35 | H1 | 01-07T08:00 | 08:39 | 1.08700 / 1.08700 / 1.08600 / 1.08600 | level_fixed high 1.08800 @07:20 (MS-9, MS-10) |
| 42 | H1 | 01-07T10:00 | 10:20 | 1.08730 / 1.08780 / 1.08730 / 1.08780 | level_fixed low 1.08580 @09:00 (MS-9, MS-10) |
| 43 | H1 | 01-07T10:00 | 10:39 | 1.08730 / 1.08800 / 1.08730 / 1.08800 | level_erased high 1.08800 (@07:20) touch (MS-7, MS-8)<br>external_moved 1.08800 @10:39 (MS-13) |
| 44 | H1 | 01-07T10:00 | 10:59 | 1.08730 / 1.08830 / 1.08730 / 1.08830 closed | erase_kind_changed high 1.08800 (@07:20) cross (MS-8)<br>external_moved 1.08830 @10:59 (MS-13) |
| 45 | H1 | 01-07T11:00 | 11:00 | 1.08830 / 1.08830 / 1.08830 / 1.08830 | external_moved 1.08830 @11:00 (MS-13) |
| 50 | H1 | 01-07T12:00 | 12:20 | 1.08680 / 1.08680 / 1.08630 / 1.08630 | level_fixed high 1.08830 @11:00 (MS-9, MS-10) |
| 52 | H1 | 01-07T12:00 | 12:59 | 1.08680 / 1.08680 / 1.08550 / 1.08550 closed | level_erased low 1.08580 (@09:00) cross (MS-7, MS-8)<br>candidate_moved 1.08550 @12:59 (MS-14) |
| 53 | H1 | 01-07T13:00 | 13:00 | 1.08550 / 1.08550 / 1.08550 / 1.08550 | candidate_moved 1.08550 @13:00 (MS-14) |
| 54 | H1 | 01-07T13:00 | 13:20 | 1.08550 / 1.08550 / 1.08500 / 1.08500 | candidate_moved 1.08500 @13:20 (MS-14) |
| 59 | H1 | 01-07T14:00 | 14:39 | 1.08600 / 1.08700 / 1.08600 / 1.08700 | level_fixed low 1.08500 @13:20 (MS-9, MS-10) |
| 66 | H1 | 01-07T16:00 | 16:20 | 1.08570 / 1.08570 / 1.08520 / 1.08520 | level_fixed high 1.08720 @15:00 (MS-9, MS-10) |
| 69 | H1 | 01-07T17:00 | 17:00 | 1.08860 / 1.08860 / 1.08860 / 1.08860 | level_erased high 1.08720 (@15:00) cross (MS-7, MS-8)<br>level_erased high 1.08830 (@11:00) cross (MS-7, MS-8)<br>level_fixed low 1.08520 @16:20 (MS-9, MS-10)<br>pair_closed 1.08400 / 1.08830 (MS-17, MS-18)<br>internal_fixed 1.08500 @13:20 (MS-15)<br>pair_opened 1.08500 (MS-17)<br>candidate_reset (MS-15)<br>external_moved 1.08860 @17:00 (MS-15) |
| 70 | H1 | 01-07T17:00 | 17:20 | 1.08860 / 1.08900 / 1.08860 / 1.08900 | external_moved 1.08900 @17:20 (MS-13) |
| 75 | H1 | 01-07T18:00 | 18:59 | 1.08800 / 1.08800 / 1.08700 / 1.08700 closed | level_fixed high 1.08900 @17:20 (MS-9, MS-10) |

## Final state

**H1**: trend up; external 1.08900; internal 1.08500; candidate None.

- live highs (nearest first): 1.08900 @01-07T17:20
- live lows (nearest first): 1.08520 @01-07T16:20, 1.08500 @01-07T13:20, 1.08400 @01-07T04:39
- erased: high 1.08800 touch, high 1.08800 cross, low 1.08580 cross, high 1.08830 cross, high 1.08720 cross
- pairs: 1.08400 / 1.08830 (closed), 1.08500 / - (open)
