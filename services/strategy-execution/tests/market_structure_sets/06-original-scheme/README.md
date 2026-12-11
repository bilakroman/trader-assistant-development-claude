# Set 06-original-scheme: the original scheme of 126 candles as versions

The 126 candles of the original scheme (`levels-and-liquidity.md` section 7, its HTML page) turned into versions:
each candle gives two versions, the open (minute :00, open = high = low = close) and the closed candle (minute :59).
A scheme candle moves from its open to its close only, so this order of prices is the one of the scheme. Price p of
the scheme is `1 + p / 10000` (1185 -> 1.11850, 910 -> 1.09100, 320 -> 1.03200); the threshold 50 -> 0.00500. H1
candles from Monday 2026-01-19 00:00; the weekend is skipped (Friday 20:00 is followed by Sunday 22:00). Candle n of
the scheme is the candle of steps 2n-1 and 2n.

What changes against the result of the prototype (section 7 of the description):

| | prototype (section 7) | this markup |
| --- | --- | --- |
| first trend | down, external at the erasing of L1 (1010) | the same: step 20, low 1.10100 erased by 979 |
| internal at the start | none | **1.10950 (1095, the high the fall started from, MS-12)**, pair 1095 opened |
| first candidate | erasing of H3 (765) -> H5 (910) | the same: step 78 (765 erased), follows to 1.09100 |
| first fixing | internal H5 910, external L3 575 | the same, and the pair **1095 / 575 closes** (step 126) |
| second candidate | erasing of H8 (570) -> H10 (830) | the same: step 182, follows to 1.08300 |
| second fixing | internal H10 830, external L8 320 | the same; the pair **910 / 320 closes** (step 246), pair 830 opened |
| trend break | none on the scheme | none: no price goes above 1095, then above 910, then above 830 |

The levels, their erasings and the pairs are new outputs: each erased level carries touch or cross (the low 320 is
touched at step 246 and crossed at step 248). The rest of the markup equals the prototype's on this scheme.


Thresholds: H1 0.00500 (the threshold 50 of the original scheme (0.00500 after the scaling); it belongs to this scheme only (test-context.md); the mean true range of the scheme is about 40, so 50 is 1.25 x ATR, kept to compare with the original result).

Steps: 252; changes: 123.

![H1 chart](chart.svg)


## Step -> changes

Version = the cumulative candle as delivered (open / high / low / close). Steps not listed bring no change (no new price, or a new price that moves only the current extremum).

| step | TF | candle | minute | version O / H / L / C | changes (rule) |
| --- | --- | --- | --- | --- | --- |
| 4 | H1 | 01-19T01:00 | 01:59 | 1.11410 / 1.11410 / 1.10980 / 1.10980 closed | level_fixed high 1.11850 @00:00 (MS-9, MS-10) |
| 12 | H1 | 01-19T05:00 | 05:59 | 1.10380 / 1.10670 / 1.10380 / 1.10670 closed | level_fixed low 1.10100 @04:00 (MS-9, MS-10) |
| 18 | H1 | 01-19T08:00 | 08:59 | 1.10560 / 1.10560 / 1.10180 / 1.10180 closed | level_fixed high 1.10950 @07:00 (MS-9, MS-10) |
| 20 | H1 | 01-19T09:00 | 09:59 | 1.10180 / 1.10180 / 1.09790 / 1.09790 closed | level_erased low 1.10100 (@04:00) cross (MS-7, MS-8)<br>trend_set down (MS-12)<br>external_moved 1.09790 @09:59 (MS-12)<br>internal_fixed 1.10950 @07:00 (MS-12)<br>pair_opened 1.10950 (MS-17) |
| 21 | H1 | 01-19T10:00 | 10:00 | 1.09790 / 1.09790 / 1.09790 / 1.09790 | external_moved 1.09790 @10:00 (MS-13) |
| 22 | H1 | 01-19T10:00 | 10:59 | 1.09790 / 1.09790 / 1.09410 / 1.09410 closed | external_moved 1.09410 @10:59 (MS-13) |
| 23 | H1 | 01-19T11:00 | 11:00 | 1.09410 / 1.09410 / 1.09410 / 1.09410 | external_moved 1.09410 @11:00 (MS-13) |
| 24 | H1 | 01-19T11:00 | 11:59 | 1.09410 / 1.09410 / 1.09020 / 1.09020 closed | external_moved 1.09020 @11:59 (MS-13) |
| 25 | H1 | 01-19T12:00 | 12:00 | 1.09020 / 1.09020 / 1.09020 / 1.09020 | external_moved 1.09020 @12:00 (MS-13) |
| 26 | H1 | 01-19T12:00 | 12:59 | 1.09020 / 1.09020 / 1.08640 / 1.08640 closed | external_moved 1.08640 @12:59 (MS-13) |
| 27 | H1 | 01-19T13:00 | 13:00 | 1.08640 / 1.08640 / 1.08640 / 1.08640 | external_moved 1.08640 @13:00 (MS-13) |
| 28 | H1 | 01-19T13:00 | 13:59 | 1.08640 / 1.08640 / 1.08250 / 1.08250 closed | external_moved 1.08250 @13:59 (MS-13) |
| 29 | H1 | 01-19T14:00 | 14:00 | 1.08250 / 1.08250 / 1.08250 / 1.08250 | external_moved 1.08250 @14:00 (MS-13) |
| 32 | H1 | 01-19T15:00 | 15:59 | 1.08620 / 1.09000 / 1.08620 / 1.09000 closed | level_fixed low 1.08250 @14:00 (MS-9, MS-10) |
| 40 | H1 | 01-19T19:00 | 19:59 | 1.09350 / 1.09350 / 1.08950 / 1.08950 closed | level_fixed high 1.09750 @18:00 (MS-9, MS-10) |
| 44 | H1 | 01-19T21:00 | 21:59 | 1.08550 / 1.08550 / 1.08150 / 1.08150 closed | level_erased low 1.08250 (@14:00) cross (MS-7, MS-8)<br>external_moved 1.08150 @21:59 (MS-13) |
| 45 | H1 | 01-19T22:00 | 22:00 | 1.08150 / 1.08150 / 1.08150 / 1.08150 | external_moved 1.08150 @22:00 (MS-13) |
| 46 | H1 | 01-19T22:00 | 22:59 | 1.08150 / 1.08150 / 1.07750 / 1.07750 closed | external_moved 1.07750 @22:59 (MS-13) |
| 47 | H1 | 01-19T23:00 | 23:00 | 1.07750 / 1.07750 / 1.07750 / 1.07750 | external_moved 1.07750 @23:00 (MS-13) |
| 48 | H1 | 01-19T23:00 | 23:59 | 1.07750 / 1.07750 / 1.07350 / 1.07350 closed | external_moved 1.07350 @23:59 (MS-13) |
| 49 | H1 | 01-20T00:00 | 00:00 | 1.07350 / 1.07350 / 1.07350 / 1.07350 | external_moved 1.07350 @00:00 (MS-13) |
| 50 | H1 | 01-20T00:00 | 00:59 | 1.07350 / 1.07350 / 1.06950 / 1.06950 closed | external_moved 1.06950 @00:59 (MS-13) |
| 51 | H1 | 01-20T01:00 | 01:00 | 1.06950 / 1.06950 / 1.06950 / 1.06950 | external_moved 1.06950 @01:00 (MS-13) |
| 52 | H1 | 01-20T01:00 | 01:59 | 1.06950 / 1.06950 / 1.06550 / 1.06550 closed | external_moved 1.06550 @01:59 (MS-13) |
| 53 | H1 | 01-20T02:00 | 02:00 | 1.06550 / 1.06550 / 1.06550 / 1.06550 | external_moved 1.06550 @02:00 (MS-13) |
| 54 | H1 | 01-20T02:00 | 02:59 | 1.06550 / 1.06550 / 1.06150 / 1.06150 closed | external_moved 1.06150 @02:59 (MS-13) |
| 55 | H1 | 01-20T03:00 | 03:00 | 1.06150 / 1.06150 / 1.06150 / 1.06150 | external_moved 1.06150 @03:00 (MS-13) |
| 56 | H1 | 01-20T03:00 | 03:59 | 1.06150 / 1.06150 / 1.05750 / 1.05750 closed | external_moved 1.05750 @03:59 (MS-13) |
| 57 | H1 | 01-20T04:00 | 04:00 | 1.05750 / 1.05750 / 1.05750 / 1.05750 | external_moved 1.05750 @04:00 (MS-13) |
| 60 | H1 | 01-20T05:00 | 05:59 | 1.06130 / 1.06510 / 1.06130 / 1.06510 closed | level_fixed low 1.05750 @04:00 (MS-9, MS-10) |
| 70 | H1 | 01-20T10:00 | 10:59 | 1.07300 / 1.07300 / 1.06950 / 1.06950 closed | level_fixed high 1.07650 @09:00 (MS-9, MS-10) |
| 76 | H1 | 01-20T13:00 | 13:59 | 1.07040 / 1.07480 / 1.07040 / 1.07480 closed | level_fixed low 1.06600 @12:00 (MS-9, MS-10) |
| 78 | H1 | 01-20T14:00 | 14:59 | 1.07480 / 1.07910 / 1.07480 / 1.07910 closed | level_erased high 1.07650 (@09:00) cross (MS-7, MS-8)<br>candidate_moved 1.07910 @14:59 (MS-14) |
| 79 | H1 | 01-20T15:00 | 15:00 | 1.07910 / 1.07910 / 1.07910 / 1.07910 | candidate_moved 1.07910 @15:00 (MS-14) |
| 80 | H1 | 01-20T15:00 | 15:59 | 1.07910 / 1.08350 / 1.07910 / 1.08350 closed | candidate_moved 1.08350 @15:59 (MS-14) |
| 81 | H1 | 01-20T16:00 | 16:00 | 1.08350 / 1.08350 / 1.08350 / 1.08350 | candidate_moved 1.08350 @16:00 (MS-14) |
| 84 | H1 | 01-20T17:00 | 17:59 | 1.07980 / 1.07980 / 1.07620 / 1.07620 closed | level_fixed high 1.08350 @16:00 (MS-9, MS-10) |
| 90 | H1 | 01-20T20:00 | 20:59 | 1.07620 / 1.07990 / 1.07620 / 1.07990 closed | level_fixed low 1.07250 @19:00 (MS-9, MS-10) |
| 92 | H1 | 01-20T21:00 | 21:59 | 1.07990 / 1.08360 / 1.07990 / 1.08360 closed | level_erased high 1.08350 (@16:00) cross (MS-7, MS-8)<br>candidate_moved 1.08360 @21:59 (MS-14) |
| 93 | H1 | 01-20T22:00 | 22:00 | 1.08360 / 1.08360 / 1.08360 / 1.08360 | candidate_moved 1.08360 @22:00 (MS-14) |
| 94 | H1 | 01-20T22:00 | 22:59 | 1.08360 / 1.08730 / 1.08360 / 1.08730 closed | candidate_moved 1.08730 @22:59 (MS-14) |
| 95 | H1 | 01-20T23:00 | 23:00 | 1.08730 / 1.08730 / 1.08730 / 1.08730 | candidate_moved 1.08730 @23:00 (MS-14) |
| 96 | H1 | 01-20T23:00 | 23:59 | 1.08730 / 1.09100 / 1.08730 / 1.09100 closed | candidate_moved 1.09100 @23:59 (MS-14) |
| 97 | H1 | 01-21T00:00 | 00:00 | 1.09100 / 1.09100 / 1.09100 / 1.09100 | candidate_moved 1.09100 @00:00 (MS-14) |
| 100 | H1 | 01-21T01:00 | 01:59 | 1.08720 / 1.08720 / 1.08330 / 1.08330 closed | level_fixed high 1.09100 @00:00 (MS-9, MS-10) |
| 106 | H1 | 01-21T04:00 | 04:59 | 1.07570 / 1.07570 / 1.07180 / 1.07180 closed | level_erased low 1.07250 (@19:00) cross (MS-7, MS-8) |
| 112 | H1 | 01-21T07:00 | 07:59 | 1.07170 / 1.07530 / 1.07170 / 1.07530 closed | level_fixed low 1.06800 @06:00 (MS-9, MS-10) |
| 118 | H1 | 01-21T10:00 | 10:59 | 1.07510 / 1.07510 / 1.07120 / 1.07120 closed | level_fixed high 1.07900 @09:00 (MS-9, MS-10) |
| 120 | H1 | 01-21T11:00 | 11:59 | 1.07120 / 1.07120 / 1.06730 / 1.06730 closed | level_erased low 1.06800 (@06:00) cross (MS-7, MS-8) |
| 122 | H1 | 01-21T12:00 | 12:59 | 1.06730 / 1.06730 / 1.06340 / 1.06340 closed | level_erased low 1.06600 (@12:00) cross (MS-7, MS-8) |
| 126 | H1 | 01-21T14:00 | 14:59 | 1.05960 / 1.05960 / 1.05570 / 1.05570 closed | level_erased low 1.05750 (@04:00) cross (MS-7, MS-8)<br>pair_closed 1.10950 / 1.05750 (MS-17, MS-18)<br>internal_fixed 1.09100 @00:00 (MS-15)<br>pair_opened 1.09100 (MS-17)<br>candidate_reset (MS-15)<br>external_moved 1.05570 @14:59 (MS-15) |
| 127 | H1 | 01-21T15:00 | 15:00 | 1.05570 / 1.05570 / 1.05570 / 1.05570 | external_moved 1.05570 @15:00 (MS-13) |
| 128 | H1 | 01-21T15:00 | 15:59 | 1.05570 / 1.05570 / 1.05180 / 1.05180 closed | external_moved 1.05180 @15:59 (MS-13) |
| 129 | H1 | 01-21T16:00 | 16:00 | 1.05180 / 1.05180 / 1.05180 / 1.05180 | external_moved 1.05180 @16:00 (MS-13) |
| 130 | H1 | 01-21T16:00 | 16:59 | 1.05180 / 1.05180 / 1.04790 / 1.04790 closed | external_moved 1.04790 @16:59 (MS-13) |
| 131 | H1 | 01-21T17:00 | 17:00 | 1.04790 / 1.04790 / 1.04790 / 1.04790 | external_moved 1.04790 @17:00 (MS-13) |
| 132 | H1 | 01-21T17:00 | 17:59 | 1.04790 / 1.04790 / 1.04400 / 1.04400 closed | external_moved 1.04400 @17:59 (MS-13) |
| 133 | H1 | 01-21T18:00 | 18:00 | 1.04400 / 1.04400 / 1.04400 / 1.04400 | external_moved 1.04400 @18:00 (MS-13) |
| 136 | H1 | 01-21T19:00 | 19:59 | 1.04780 / 1.05160 / 1.04780 / 1.05160 closed | level_fixed low 1.04400 @18:00 (MS-9, MS-10) |
| 146 | H1 | 01-22T00:00 | 00:59 | 1.05910 / 1.05910 / 1.05520 / 1.05520 closed | level_fixed high 1.06300 @23:00 (MS-9, MS-10) |
| 152 | H1 | 01-22T03:00 | 03:59 | 1.04750 / 1.04750 / 1.04360 / 1.04360 closed | level_erased low 1.04400 (@18:00) cross (MS-7, MS-8)<br>external_moved 1.04360 @03:59 (MS-13) |
| 153 | H1 | 01-22T04:00 | 04:00 | 1.04360 / 1.04360 / 1.04360 / 1.04360 | external_moved 1.04360 @04:00 (MS-13) |
| 154 | H1 | 01-22T04:00 | 04:59 | 1.04360 / 1.04360 / 1.03980 / 1.03980 closed | external_moved 1.03980 @04:59 (MS-13) |
| 155 | H1 | 01-22T05:00 | 05:00 | 1.03980 / 1.03980 / 1.03980 / 1.03980 | external_moved 1.03980 @05:00 (MS-13) |
| 156 | H1 | 01-22T05:00 | 05:59 | 1.03980 / 1.03980 / 1.03590 / 1.03590 closed | external_moved 1.03590 @05:59 (MS-13) |
| 157 | H1 | 01-22T06:00 | 06:00 | 1.03590 / 1.03590 / 1.03590 / 1.03590 | external_moved 1.03590 @06:00 (MS-13) |
| 158 | H1 | 01-22T06:00 | 06:59 | 1.03590 / 1.03590 / 1.03200 / 1.03200 closed | external_moved 1.03200 @06:59 (MS-13) |
| 159 | H1 | 01-22T07:00 | 07:00 | 1.03200 / 1.03200 / 1.03200 / 1.03200 | external_moved 1.03200 @07:00 (MS-13) |
| 162 | H1 | 01-22T08:00 | 08:59 | 1.03620 / 1.04030 / 1.03620 / 1.04030 closed | level_fixed low 1.03200 @07:00 (MS-9, MS-10) |
| 174 | H1 | 01-22T14:00 | 14:59 | 1.05430 / 1.05430 / 1.05170 / 1.05170 closed | level_fixed high 1.05700 @13:00 (MS-9, MS-10) |
| 180 | H1 | 01-22T17:00 | 17:59 | 1.05280 / 1.05650 / 1.05280 / 1.05650 closed | level_fixed low 1.04900 @16:00 (MS-9, MS-10) |
| 182 | H1 | 01-22T18:00 | 18:59 | 1.05650 / 1.06020 / 1.05650 / 1.06020 closed | level_erased high 1.05700 (@13:00) cross (MS-7, MS-8)<br>candidate_moved 1.06020 @18:59 (MS-14) |
| 183 | H1 | 01-22T19:00 | 19:00 | 1.06020 / 1.06020 / 1.06020 / 1.06020 | candidate_moved 1.06020 @19:00 (MS-14) |
| 184 | H1 | 01-22T19:00 | 19:59 | 1.06020 / 1.06400 / 1.06020 / 1.06400 closed | level_erased high 1.06300 (@23:00) cross (MS-7, MS-8)<br>candidate_moved 1.06400 @19:59 (MS-14) |
| 185 | H1 | 01-22T20:00 | 20:00 | 1.06400 / 1.06400 / 1.06400 / 1.06400 | candidate_moved 1.06400 @20:00 (MS-14) |
| 186 | H1 | 01-22T20:00 | 20:59 | 1.06400 / 1.06780 / 1.06400 / 1.06780 closed | candidate_moved 1.06780 @20:59 (MS-14) |
| 187 | H1 | 01-22T21:00 | 21:00 | 1.06780 / 1.06780 / 1.06780 / 1.06780 | candidate_moved 1.06780 @21:00 (MS-14) |
| 188 | H1 | 01-22T21:00 | 21:59 | 1.06780 / 1.07150 / 1.06780 / 1.07150 closed | candidate_moved 1.07150 @21:59 (MS-14) |
| 189 | H1 | 01-22T22:00 | 22:00 | 1.07150 / 1.07150 / 1.07150 / 1.07150 | candidate_moved 1.07150 @22:00 (MS-14) |
| 192 | H1 | 01-22T23:00 | 23:59 | 1.06880 / 1.06880 / 1.06620 / 1.06620 closed | level_fixed high 1.07150 @22:00 (MS-9, MS-10) |
| 198 | H1 | 01-23T02:00 | 02:59 | 1.06740 / 1.07130 / 1.06740 / 1.07130 closed | level_fixed low 1.06350 @01:00 (MS-9, MS-10) |
| 200 | H1 | 01-23T03:00 | 03:59 | 1.07130 / 1.07520 / 1.07130 / 1.07520 closed | level_erased high 1.07150 (@22:00) cross (MS-7, MS-8)<br>candidate_moved 1.07520 @03:59 (MS-14) |
| 201 | H1 | 01-23T04:00 | 04:00 | 1.07520 / 1.07520 / 1.07520 / 1.07520 | candidate_moved 1.07520 @04:00 (MS-14) |
| 202 | H1 | 01-23T04:00 | 04:59 | 1.07520 / 1.07910 / 1.07520 / 1.07910 closed | level_erased high 1.07900 (@09:00) cross (MS-7, MS-8)<br>candidate_moved 1.07910 @04:59 (MS-14) |
| 203 | H1 | 01-23T05:00 | 05:00 | 1.07910 / 1.07910 / 1.07910 / 1.07910 | candidate_moved 1.07910 @05:00 (MS-14) |
| 204 | H1 | 01-23T05:00 | 05:59 | 1.07910 / 1.08300 / 1.07910 / 1.08300 closed | candidate_moved 1.08300 @05:59 (MS-14) |
| 205 | H1 | 01-23T06:00 | 06:00 | 1.08300 / 1.08300 / 1.08300 / 1.08300 | candidate_moved 1.08300 @06:00 (MS-14) |
| 208 | H1 | 01-23T07:00 | 07:59 | 1.07920 / 1.07920 / 1.07530 / 1.07530 closed | level_fixed high 1.08300 @06:00 (MS-9, MS-10) |
| 216 | H1 | 01-23T11:00 | 11:59 | 1.06380 / 1.06380 / 1.05990 / 1.05990 closed | level_erased low 1.06350 (@01:00) cross (MS-7, MS-8) |
| 222 | H1 | 01-23T14:00 | 14:59 | 1.05220 / 1.05220 / 1.04840 / 1.04840 closed | level_erased low 1.04900 (@16:00) cross (MS-7, MS-8) |
| 228 | H1 | 01-23T17:00 | 17:59 | 1.04860 / 1.05280 / 1.04860 / 1.05280 closed | level_fixed low 1.04450 @16:00 (MS-9, MS-10) |
| 236 | H1 | 01-25T22:00 | 22:59 | 1.05680 / 1.05680 / 1.05270 / 1.05270 closed | level_fixed high 1.06100 @20:00 (MS-9, MS-10) |
| 240 | H1 | 01-26T00:00 | 00:59 | 1.04860 / 1.04860 / 1.04440 / 1.04440 closed | level_erased low 1.04450 (@16:00) cross (MS-7, MS-8) |
| 246 | H1 | 01-26T03:00 | 03:59 | 1.03610 / 1.03610 / 1.03200 / 1.03200 closed | level_erased low 1.03200 (@07:00) touch (MS-7, MS-8)<br>pair_closed 1.09100 / 1.03200 (MS-17, MS-18)<br>internal_fixed 1.08300 @06:00 (MS-15)<br>pair_opened 1.08300 (MS-17)<br>candidate_reset (MS-15)<br>external_moved 1.03200 @03:59 (MS-15) |
| 247 | H1 | 01-26T04:00 | 04:00 | 1.03200 / 1.03200 / 1.03200 / 1.03200 | external_moved 1.03200 @04:00 (MS-13) |
| 248 | H1 | 01-26T04:00 | 04:59 | 1.03200 / 1.03200 / 1.02780 / 1.02780 closed | erase_kind_changed low 1.03200 (@07:00) cross (MS-8)<br>external_moved 1.02780 @04:59 (MS-13) |
| 249 | H1 | 01-26T05:00 | 05:00 | 1.02780 / 1.02780 / 1.02780 / 1.02780 | external_moved 1.02780 @05:00 (MS-13) |
| 250 | H1 | 01-26T05:00 | 05:59 | 1.02780 / 1.02780 / 1.02360 / 1.02360 closed | external_moved 1.02360 @05:59 (MS-13) |
| 251 | H1 | 01-26T06:00 | 06:00 | 1.02360 / 1.02360 / 1.02360 / 1.02360 | external_moved 1.02360 @06:00 (MS-13) |
| 252 | H1 | 01-26T06:00 | 06:59 | 1.02360 / 1.02360 / 1.01950 / 1.01950 closed | external_moved 1.01950 @06:59 (MS-13) |

## Final state

**H1**: trend down; external 1.01950; internal 1.08300; candidate None.

- live highs (nearest first): 1.06100 @01-23T20:00, 1.08300 @01-23T06:00, 1.09100 @01-21T00:00, 1.09750 @01-19T18:00, 1.10950 @01-19T07:00, 1.11850 @01-19T00:00
- live lows (nearest first): none
- erased: low 1.10100 cross, low 1.08250 cross, low 1.05750 cross, high 1.07650 cross, low 1.06600 cross, high 1.08350 cross, low 1.07250 cross, low 1.06800 cross, high 1.07900 cross, low 1.04400 cross, high 1.06300 cross, low 1.03200 cross, high 1.05700 cross, low 1.04900 cross, high 1.07150 cross, low 1.06350 cross, low 1.04450 cross
- pairs: 1.10950 / 1.05750 (closed), 1.09100 / 1.03200 (closed), 1.08300 / - (open)
