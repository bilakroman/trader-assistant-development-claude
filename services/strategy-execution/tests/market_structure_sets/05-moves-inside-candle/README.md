# Set 05-moves-inside-candle: moves inside a candle

H1, EURUSD. Steps 1-56: 14 quiet candles in a 14-pip band (46..60 pips above 1.08000): they give the ATR of the threshold and no level (the band is narrower than the threshold). Then one candle at a time with hand-made versions. Candle 08:00 rises to 80 pips above 1.08000, dips inside the candle by 22 pips (no new price, nothing fixed), rises to 84. Candle 09:00 extends its low by 22 pips (fixes the high), repeats a version, rises 20 pips (fixes the low). After the first version of 10:00, a version of 09:00 arrives and is dropped. The 10:00 version at minute 30 extends both sides: the low (farther from close) is processed first: it sets the first trend down, then the high breaks it.

Thresholds: H1 0.00200 (ATR(14) of the 14 quiet closed candles before the action (steps 1-56) = 0.00130; 1.5 x ATR = 0.00195, rounded to 0.00200 (MS-20, MS-21)).

Steps: 74; changes: 16.

![H1 chart](chart.svg)


## Step -> changes

Version = the cumulative candle as delivered (open / high / low / close). Every step from step 57 is listed; earlier steps not listed bring no change.

| step | TF | candle | minute | version O / H / L / C | changes (rule) |
| --- | --- | --- | --- | --- | --- |
| 57 | H1 | 01-06T08:00 | 08:00 | 1.08500 / 1.08500 / 1.08500 / 1.08500 | none |
| 58 | H1 | 01-06T08:00 | 08:10 | 1.08500 / 1.08620 / 1.08500 / 1.08620 | none |
| 59 | H1 | 01-06T08:00 | 08:20 | 1.08500 / 1.08800 / 1.08500 / 1.08800 | none |
| 60 | H1 | 01-06T08:00 | 08:30 | 1.08500 / 1.08800 / 1.08500 / 1.08660 | *inside the candle: 80 -> 66, no new price*<br>none |
| 61 | H1 | 01-06T08:00 | 08:35 | 1.08500 / 1.08800 / 1.08500 / 1.08580 | *inside the candle: dip of 22 pips >= threshold, no new price, nothing fixed (MS-11)*<br>none |
| 62 | H1 | 01-06T08:00 | 08:40 | 1.08500 / 1.08840 / 1.08500 / 1.08840 | *the high only rises within the candle (MS-11)*<br>none |
| 63 | H1 | 01-06T08:00 | 08:59 | 1.08500 / 1.08840 / 1.08500 / 1.08780 closed | none |
| 64 | H1 | 01-06T09:00 | 09:00 | 1.08780 / 1.08780 / 1.08780 / 1.08780 | *new candle: high = low = 78, one price (MS-5, reading 6); 6 pips below 84, nothing*<br>none |
| 65 | H1 | 01-06T09:00 | 09:10 | 1.08780 / 1.08780 / 1.08620 / 1.08620 | *a dip of 22 pips that extends the candle fixes the high (reading 5)*<br>level_fixed high 1.08840 @08:40 (MS-9, MS-10) |
| 66 | H1 | 01-06T09:00 | 09:11 | 1.08780 / 1.08780 / 1.08620 / 1.08620 | *the same version repeated: no change (MS-5)*<br>none |
| 67 | H1 | 01-06T09:00 | 09:20 | 1.08780 / 1.08820 / 1.08620 / 1.08800 | level_fixed low 1.08620 @09:10 (MS-9, MS-10) |
| 68 | H1 | 01-06T09:00 | 09:30 | 1.08780 / 1.08820 / 1.08620 / 1.08700 | none |
| 69 | H1 | 01-06T09:00 | 09:59 | 1.08780 / 1.08820 / 1.08620 / 1.08740 closed | none |
| 70 | H1 | 01-06T10:00 | 10:00 | 1.08740 / 1.08740 / 1.08740 / 1.08740 | none |
| 71 | H1 | 01-06T10:00 | 10:15 | 1.08740 / 1.08760 / 1.08740 / 1.08760 | none |
| 72 | H1 | 01-06T09:00 | 10:16 | 1.08780 / 1.08820 / 1.08550 / 1.08580 | *a version of the 09:00 candle after the 10:00 candle: older than the current candle, dropped (MS-6, NC-I7-02)*<br>dropped: older than the current candle (MS-6) |
| 73 | H1 | 01-06T10:00 | 10:30 | 1.08740 / 1.08880 / 1.08600 / 1.08860 | *both sides extended in one version: the low 60 is farther from close 86, it goes first (MS-5)*<br>level_erased low 1.08620 (@09:10) cross (MS-7, MS-8)<br>level_fixed high 1.08820 @09:20 (MS-9, MS-10)<br>trend_set down (MS-12)<br>external_moved 1.08600 @10:30 (MS-12)<br>internal_fixed 1.08820 @09:20 (MS-12)<br>pair_opened 1.08820 (MS-17)<br>level_erased high 1.08820 (@09:20) cross (MS-7, MS-8)<br>level_erased high 1.08840 (@08:40) cross (MS-7, MS-8)<br>level_fixed low 1.08600 @10:30 (MS-9, MS-10)<br>trend_break up (MS-16)<br>pair_closed 1.08820 / 1.08600 (MS-17, MS-18)<br>internal_fixed 1.08600 @10:30 (MS-16)<br>pair_opened 1.08600 (MS-17)<br>external_moved 1.08880 @10:30 (MS-16) |
| 74 | H1 | 01-06T10:00 | 10:59 | 1.08740 / 1.08880 / 1.08600 / 1.08860 closed | none |

## Final state

**H1**: trend up; external 1.08880; internal 1.08600; candidate None.

- live highs (nearest first): none
- live lows (nearest first): 1.08600 @01-06T10:30
- erased: high 1.08840 cross, low 1.08620 cross, high 1.08820 cross
- pairs: 1.08820 / 1.08600 (closed), 1.08600 / - (open)
