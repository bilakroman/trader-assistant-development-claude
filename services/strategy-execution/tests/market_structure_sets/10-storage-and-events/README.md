# Set 10-storage-and-events: storage and events: H1, M5, M3 together

H1, M5 and M3 of EURUSD marked together from one market: one M1 price a minute moving 0.3 pip a minute along the
path (pips above 1.08000) 50 -> 80 -> 50 -> 79 -> 45 -> 73 -> 40 -> 75 -> 38 -> 85 -> 30 -> 90 -> 25 -> 55, from
Monday 2026-02-02 00:00. The candles of each timeframe are built from these prices. Versions, in minute order: H1
every 5 minutes (its version at :59 is the closed one), M5 and M3 one closed version at the last minute of each
candle; in one minute H1 comes first, then M5, then M3. The `minute` of a version is that M1 minute.

The H1 markup (table below): first trend down at step 288 (internal 79); the pair 79 / 40 closes by the fixing of
the candidate 75 (step 622, MS-15); then the swings widen, and each one breaks the trend (steps 721, 860, 1014,
1172), so every break closes a pair (MS-17). At step 1014 the 4th H1 pair closes: the storage of M5 and M3 starts
(reading 10): the boundary is the earliest point of the last 4 closed H1 pairs (the internal 79 at 04:59); at
step 1172 the 5th pair closes and the boundary moves to 12:14 (the internal 75). The M5 and M3 levels earlier than
the boundary (here all of them already erased, since the swings widen) are dropped with a `hide`, and so are the
`int` markers of their closed pairs whose internal is earlier (reading 9). H1 keeps everything.

Expected file: per step `changes` (the vocabulary) and `events` (`marker_id`, `action`, `timeframe`, `minute` =
`event_time`, `text`); `storage_boundaries`; the final state per timeframe with `markers_shown` (ids not hidden).
Events: a level is created at the minute of its extremum when it is fixed, updated on erasing (`touched` /
`crossed`); a moving external or candidate hides the old id and creates a new one (same minute: no event);
`candidate_reset` hides; trend and break markers are created, never hidden (reading 13); a `hide` carries the last
text and the minute of the version that causes it.

Thresholds: H1 0.00270 (ATR(14) of the last 14 closed H1 candles = 0.00168; threshold = 1.61 x ATR (MS-20, MS-21: the starting multiplier 1.5, rounded to a whole tenth of a pip)); M5 0.00022 (ATR(14) of the last 14 closed M5 candles = 0.00015; threshold = 1.47 x ATR (MS-20, MS-21: the starting multiplier 1.5, rounded to a whole tenth of a pip)); M3 0.00014 (ATR(14) of the last 14 closed M3 candles = 0.00009; threshold = 1.59 x ATR (MS-20, MS-21: the starting multiplier 1.5, rounded to a whole tenth of a pip)).

Steps: 1258; changes: 332; marker events: 373.

![H1](chart-H1.svg)

![M5](chart-M5.svg)

![M3](chart-M3.svg)

## Storage

Step 1014: an H1 pair closes, 5 closed H1 pairs in all at the end; boundary 2026-02-02T04:59 = the earliest point of the last 4 closed H1 pairs.

- hide `M5:level:20260202T0144:high` @23:04 "M5 high crossed"
- hide `M5:level:20260202T0324:low` @23:04 "M5 low crossed"
- hide `M3:level:20260202T0141:high` @23:04 "M3 high crossed"
- hide `M3:level:20260202T0323:low` @23:04 "M3 low crossed"

Step 1172: an H1 pair closes, 5 closed H1 pairs in all at the end; boundary 2026-02-02T12:14 = the earliest point of the last 4 closed H1 pairs.

- hide `M5:level:20260202T0459:high` @02:39 "M5 high crossed"
- hide `M5:level:20260202T0654:low` @02:39 "M5 low crossed"
- hide `M5:level:20260202T0829:high` @02:39 "M5 high crossed"
- hide `M5:level:20260202T1019:low` @02:39 "M5 low crossed"
- hide `M5:int:20260202T0459:down` @02:39 "M5 int liq"
- hide `M3:level:20260202T0459:high` @02:39 "M3 high crossed"
- hide `M3:level:20260202T0653:low` @02:39 "M3 low crossed"
- hide `M3:level:20260202T0826:high` @02:39 "M3 high crossed"
- hide `M3:level:20260202T1017:low` @02:39 "M3 low crossed"
- hide `M3:int:20260202T0459:down` @02:39 "M3 int liq"

No `hide` of an H1 level appears anywhere in the set.

## H1: step -> changes and marker events

Steps of this timeframe not listed bring no change and no event.

| step | candle | minute | version O / H / L / C | changes (rule) | marker events |
| --- | --- | --- | --- | --- | --- |
| 141 | 02-02T03:00 | 03:14 | 1.08563 / 1.08563 / 1.08518 / 1.08518 | level_fixed high 1.08800 @01:44 (MS-9, MS-10) | create `H1:level:20260202T0144:high` @01:44 "H1 high" |
| 215 | 02-02T04:00 | 04:54 | 1.08617 / 1.08782 / 1.08617 / 1.08782 | level_fixed low 1.08500 @03:24 (MS-9, MS-10) | create `H1:level:20260202T0324:low` @03:24 "H1 low" |
| 284 | 02-02T06:00 | 06:29 | 1.08604 / 1.08604 / 1.08514 / 1.08514 | level_fixed high 1.08790 @04:59 (MS-9, MS-10) | create `H1:level:20260202T0459:high` @04:59 "H1 high" |
| 288 | 02-02T06:00 | 06:34 | 1.08604 / 1.08604 / 1.08499 / 1.08499 | level_erased low 1.08500 (@03:24) cross (MS-7, MS-8)<br>trend_set down (MS-12)<br>external_moved 1.08499 @06:34 (MS-12)<br>internal_fixed 1.08790 @04:59 (MS-12)<br>pair_opened 1.08790 (MS-17) | update `H1:level:20260202T0324:low` @06:34 "H1 low crossed"<br>create `H1:trend:20260202T0634:down` @06:34 "H1 trend down"<br>create `H1:ext:20260202T0634:down` @06:34 "H1 ext liq"<br>create `H1:int:20260202T0459:down` @04:59 "H1 int liq" |
| 292 | 02-02T06:00 | 06:39 | 1.08604 / 1.08604 / 1.08484 / 1.08484 | external_moved 1.08484 @06:39 (MS-13) | hide `H1:ext:20260202T0634:down` @06:39 "H1 ext liq"<br>create `H1:ext:20260202T0639:down` @06:39 "H1 ext liq" |
| 295 | 02-02T06:00 | 06:44 | 1.08604 / 1.08604 / 1.08469 / 1.08469 | external_moved 1.08469 @06:44 (MS-13) | hide `H1:ext:20260202T0639:down` @06:44 "H1 ext liq"<br>create `H1:ext:20260202T0644:down` @06:44 "H1 ext liq" |
| 299 | 02-02T06:00 | 06:49 | 1.08604 / 1.08604 / 1.08454 / 1.08454 | external_moved 1.08454 @06:49 (MS-13) | hide `H1:ext:20260202T0644:down` @06:49 "H1 ext liq"<br>create `H1:ext:20260202T0649:down` @06:49 "H1 ext liq" |
| 303 | 02-02T06:00 | 06:54 | 1.08604 / 1.08604 / 1.08450 / 1.08459 | external_moved 1.08450 @06:54 (MS-13) | hide `H1:ext:20260202T0649:down` @06:54 "H1 ext liq"<br>create `H1:ext:20260202T0654:down` @06:54 "H1 ext liq" |
| 369 | 02-02T08:00 | 08:24 | 1.08654 / 1.08729 / 1.08654 / 1.08729 | level_fixed low 1.08450 @06:54 (MS-9, MS-10) | create `H1:level:20260202T0654:low` @06:54 "H1 low" |
| 438 | 02-02T09:00 | 09:59 | 1.08628 / 1.08628 / 1.08448 / 1.08448 closed | level_erased low 1.08450 (@06:54) cross (MS-7, MS-8)<br>level_fixed high 1.08730 @08:29 (MS-9, MS-10)<br>external_moved 1.08448 @09:59 (MS-13) | update `H1:level:20260202T0654:low` @09:59 "H1 low crossed"<br>create `H1:level:20260202T0829:high` @08:29 "H1 high"<br>hide `H1:ext:20260202T0654:down` @09:59 "H1 ext liq"<br>create `H1:ext:20260202T0959:down` @09:59 "H1 ext liq" |
| 442 | 02-02T10:00 | 10:04 | 1.08448 / 1.08448 / 1.08433 / 1.08433 | external_moved 1.08448 @10:04 (MS-13)<br>external_moved 1.08433 @10:04 (MS-13) | hide `H1:ext:20260202T0959:down` @10:04 "H1 ext liq"<br>create `H1:ext:20260202T1004:down` @10:04 "H1 ext liq" |
| 446 | 02-02T10:00 | 10:09 | 1.08448 / 1.08448 / 1.08418 / 1.08418 | external_moved 1.08418 @10:09 (MS-13) | hide `H1:ext:20260202T1004:down` @10:09 "H1 ext liq"<br>create `H1:ext:20260202T1009:down` @10:09 "H1 ext liq" |
| 449 | 02-02T10:00 | 10:14 | 1.08448 / 1.08448 / 1.08403 / 1.08403 | external_moved 1.08403 @10:14 (MS-13) | hide `H1:ext:20260202T1009:down` @10:14 "H1 ext liq"<br>create `H1:ext:20260202T1014:down` @10:14 "H1 ext liq" |
| 453 | 02-02T10:00 | 10:19 | 1.08448 / 1.08448 / 1.08400 / 1.08412 | external_moved 1.08400 @10:19 (MS-13) | hide `H1:ext:20260202T1014:down` @10:19 "H1 ext liq"<br>create `H1:ext:20260202T1019:down` @10:19 "H1 ext liq" |
| 519 | 02-02T11:00 | 11:49 | 1.08532 / 1.08682 / 1.08532 / 1.08682 | level_fixed low 1.08400 @10:19 (MS-9, MS-10) | create `H1:level:20260202T1019:low` @10:19 "H1 low" |
| 534 | 02-02T12:00 | 12:09 | 1.08712 / 1.08742 / 1.08712 / 1.08742 | level_erased high 1.08730 (@08:29) cross (MS-7, MS-8)<br>candidate_moved 1.08742 @12:09 (MS-14) | update `H1:level:20260202T0829:high` @12:09 "H1 high crossed"<br>create `H1:cand:20260202T1209:down` @12:09 "H1 candidate" |
| 537 | 02-02T12:00 | 12:14 | 1.08712 / 1.08750 / 1.08712 / 1.08744 | candidate_moved 1.08750 @12:14 (MS-14) | hide `H1:cand:20260202T1209:down` @12:14 "H1 candidate"<br>create `H1:cand:20260202T1214:down` @12:14 "H1 candidate" |
| 603 | 02-02T13:00 | 13:44 | 1.08609 / 1.08609 / 1.08474 / 1.08474 | level_fixed high 1.08750 @12:14 (MS-9, MS-10) | create `H1:level:20260202T1214:high` @12:14 "H1 high" |
| 622 | 02-02T14:00 | 14:09 | 1.08429 / 1.08429 / 1.08399 / 1.08399 | level_erased low 1.08400 (@10:19) cross (MS-7, MS-8)<br>pair_closed 1.08790 / 1.08400 (MS-17, MS-18)<br>internal_fixed 1.08750 @12:14 (MS-15)<br>pair_opened 1.08750 (MS-17)<br>candidate_reset (MS-15)<br>external_moved 1.08399 @14:09 (MS-15) | update `H1:level:20260202T1019:low` @14:09 "H1 low crossed"<br>create `H1:int:20260202T1214:down` @12:14 "H1 int liq"<br>hide `H1:cand:20260202T1214:down` @14:09 "H1 candidate"<br>hide `H1:ext:20260202T1019:down` @14:09 "H1 ext liq"<br>create `H1:ext:20260202T1409:down` @14:09 "H1 ext liq" |
| 625 | 02-02T14:00 | 14:14 | 1.08429 / 1.08429 / 1.08384 / 1.08384 | external_moved 1.08384 @14:14 (MS-13) | hide `H1:ext:20260202T1409:down` @14:14 "H1 ext liq"<br>create `H1:ext:20260202T1414:down` @14:14 "H1 ext liq" |
| 629 | 02-02T14:00 | 14:19 | 1.08429 / 1.08429 / 1.08380 / 1.08389 | external_moved 1.08380 @14:19 (MS-13) | hide `H1:ext:20260202T1414:down` @14:19 "H1 ext liq"<br>create `H1:ext:20260202T1419:down` @14:19 "H1 ext liq" |
| 695 | 02-02T15:00 | 15:49 | 1.08509 / 1.08659 / 1.08509 / 1.08659 | level_fixed low 1.08380 @14:19 (MS-9, MS-10) | create `H1:level:20260202T1419:low` @14:19 "H1 low" |
| 721 | 02-02T16:00 | 16:24 | 1.08689 / 1.08764 / 1.08689 / 1.08764 | level_erased high 1.08750 (@12:14) cross (MS-7, MS-8)<br>trend_break up (MS-16)<br>pair_closed 1.08750 / 1.08380 (MS-17, MS-18)<br>internal_fixed 1.08380 @14:19 (MS-16)<br>pair_opened 1.08380 (MS-17)<br>external_moved 1.08764 @16:24 (MS-16) | update `H1:level:20260202T1214:high` @16:24 "H1 high crossed"<br>create `H1:break:20260202T1624:up` @16:24 "trend break H1"<br>create `H1:int:20260202T1419:up` @14:19 "H1 int liq"<br>hide `H1:ext:20260202T1419:down` @16:24 "H1 ext liq"<br>create `H1:ext:20260202T1624:up` @16:24 "H1 ext liq" |
| 724 | 02-02T16:00 | 16:29 | 1.08689 / 1.08779 / 1.08689 / 1.08779 | external_moved 1.08779 @16:29 (MS-13) | hide `H1:ext:20260202T1624:up` @16:29 "H1 ext liq"<br>create `H1:ext:20260202T1629:up` @16:29 "H1 ext liq" |
| 728 | 02-02T16:00 | 16:34 | 1.08689 / 1.08794 / 1.08689 / 1.08794 | level_erased high 1.08790 (@04:59) cross (MS-7, MS-8)<br>external_moved 1.08794 @16:34 (MS-13) | update `H1:level:20260202T0459:high` @16:34 "H1 high crossed"<br>hide `H1:ext:20260202T1629:up` @16:34 "H1 ext liq"<br>create `H1:ext:20260202T1634:up` @16:34 "H1 ext liq" |
| 732 | 02-02T16:00 | 16:39 | 1.08689 / 1.08809 / 1.08689 / 1.08809 | level_erased high 1.08800 (@01:44) cross (MS-7, MS-8)<br>external_moved 1.08809 @16:39 (MS-13) | update `H1:level:20260202T0144:high` @16:39 "H1 high crossed"<br>hide `H1:ext:20260202T1634:up` @16:39 "H1 ext liq"<br>create `H1:ext:20260202T1639:up` @16:39 "H1 ext liq" |
| 735 | 02-02T16:00 | 16:44 | 1.08689 / 1.08824 / 1.08689 / 1.08824 | external_moved 1.08824 @16:44 (MS-13) | hide `H1:ext:20260202T1639:up` @16:44 "H1 ext liq"<br>create `H1:ext:20260202T1644:up` @16:44 "H1 ext liq" |
| 739 | 02-02T16:00 | 16:49 | 1.08689 / 1.08839 / 1.08689 / 1.08839 | external_moved 1.08839 @16:49 (MS-13) | hide `H1:ext:20260202T1644:up` @16:49 "H1 ext liq"<br>create `H1:ext:20260202T1649:up` @16:49 "H1 ext liq" |
| 743 | 02-02T16:00 | 16:54 | 1.08689 / 1.08850 / 1.08689 / 1.08847 | external_moved 1.08850 @16:54 (MS-13) | hide `H1:ext:20260202T1649:up` @16:54 "H1 ext liq"<br>create `H1:ext:20260202T1654:up` @16:54 "H1 ext liq" |
| 809 | 02-02T18:00 | 18:24 | 1.08652 / 1.08652 / 1.08577 / 1.08577 | level_fixed high 1.08850 @16:54 (MS-9, MS-10) | create `H1:level:20260202T1654:high` @16:54 "H1 high" |
| 860 | 02-02T19:00 | 19:34 | 1.08472 / 1.08472 / 1.08367 / 1.08367 | level_erased low 1.08380 (@14:19) cross (MS-7, MS-8)<br>trend_break down (MS-16)<br>pair_closed 1.08380 / 1.08850 (MS-17, MS-18)<br>internal_fixed 1.08850 @16:54 (MS-16)<br>pair_opened 1.08850 (MS-17)<br>external_moved 1.08367 @19:34 (MS-16) | update `H1:level:20260202T1419:low` @19:34 "H1 low crossed"<br>create `H1:break:20260202T1934:down` @19:34 "trend break H1"<br>create `H1:int:20260202T1654:down` @16:54 "H1 int liq"<br>hide `H1:ext:20260202T1654:up` @19:34 "H1 ext liq"<br>create `H1:ext:20260202T1934:down` @19:34 "H1 ext liq" |
| 864 | 02-02T19:00 | 19:39 | 1.08472 / 1.08472 / 1.08352 / 1.08352 | external_moved 1.08352 @19:39 (MS-13) | hide `H1:ext:20260202T1934:down` @19:39 "H1 ext liq"<br>create `H1:ext:20260202T1939:down` @19:39 "H1 ext liq" |
| 867 | 02-02T19:00 | 19:44 | 1.08472 / 1.08472 / 1.08337 / 1.08337 | external_moved 1.08337 @19:44 (MS-13) | hide `H1:ext:20260202T1939:down` @19:44 "H1 ext liq"<br>create `H1:ext:20260202T1944:down` @19:44 "H1 ext liq" |
| 871 | 02-02T19:00 | 19:49 | 1.08472 / 1.08472 / 1.08322 / 1.08322 | external_moved 1.08322 @19:49 (MS-13) | hide `H1:ext:20260202T1944:down` @19:49 "H1 ext liq"<br>create `H1:ext:20260202T1949:down` @19:49 "H1 ext liq" |
| 875 | 02-02T19:00 | 19:54 | 1.08472 / 1.08472 / 1.08307 / 1.08307 | external_moved 1.08307 @19:54 (MS-13) | hide `H1:ext:20260202T1949:down` @19:54 "H1 ext liq"<br>create `H1:ext:20260202T1954:down` @19:54 "H1 ext liq" |
| 878 | 02-02T19:00 | 19:59 | 1.08472 / 1.08472 / 1.08300 / 1.08306 closed | external_moved 1.08300 @19:59 (MS-13) | hide `H1:ext:20260202T1954:down` @19:59 "H1 ext liq"<br>create `H1:ext:20260202T1959:down` @19:59 "H1 ext liq" |
| 944 | 02-02T21:00 | 21:29 | 1.08486 / 1.08576 / 1.08486 / 1.08576 | level_fixed low 1.08300 @19:59 (MS-9, MS-10) | create `H1:level:20260202T1959:low` @19:59 "H1 low" |
| 1014 | 02-02T23:00 | 23:04 | 1.08846 / 1.08861 / 1.08846 / 1.08861 | level_erased high 1.08850 (@16:54) cross (MS-7, MS-8)<br>trend_break up (MS-16)<br>pair_closed 1.08850 / 1.08300 (MS-17, MS-18)<br>internal_fixed 1.08300 @19:59 (MS-16)<br>pair_opened 1.08300 (MS-17)<br>external_moved 1.08861 @23:04 (MS-16)<br>*storage boundary 02-02T04:59 (earliest point of the last 4 closed H1 pairs)* | update `H1:level:20260202T1654:high` @23:04 "H1 high crossed"<br>create `H1:break:20260202T2304:up` @23:04 "trend break H1"<br>create `H1:int:20260202T1959:up` @19:59 "H1 int liq"<br>hide `H1:ext:20260202T1959:down` @23:04 "H1 ext liq"<br>create `H1:ext:20260202T2304:up` @23:04 "H1 ext liq"<br>hide `M5:level:20260202T0144:high` @23:04 "M5 high crossed"<br>hide `M5:level:20260202T0324:low` @23:04 "M5 low crossed"<br>hide `M3:level:20260202T0141:high` @23:04 "M3 high crossed"<br>hide `M3:level:20260202T0323:low` @23:04 "M3 low crossed" |
| 1018 | 02-02T23:00 | 23:09 | 1.08846 / 1.08876 / 1.08846 / 1.08876 | external_moved 1.08876 @23:09 (MS-13) | hide `H1:ext:20260202T2304:up` @23:09 "H1 ext liq"<br>create `H1:ext:20260202T2309:up` @23:09 "H1 ext liq" |
| 1021 | 02-02T23:00 | 23:14 | 1.08846 / 1.08891 / 1.08846 / 1.08891 | external_moved 1.08891 @23:14 (MS-13) | hide `H1:ext:20260202T2309:up` @23:14 "H1 ext liq"<br>create `H1:ext:20260202T2314:up` @23:14 "H1 ext liq" |
| 1025 | 02-02T23:00 | 23:19 | 1.08846 / 1.08900 / 1.08846 / 1.08894 | external_moved 1.08900 @23:19 (MS-13) | hide `H1:ext:20260202T2314:up` @23:19 "H1 ext liq"<br>create `H1:ext:20260202T2319:up` @23:19 "H1 ext liq" |
| 1091 | 02-03T00:00 | 00:49 | 1.08774 / 1.08774 / 1.08624 / 1.08624 | level_fixed high 1.08900 @23:19 (MS-9, MS-10) | create `H1:level:20260202T2319:high` @23:19 "H1 high" |
| 1172 | 02-03T02:00 | 02:39 | 1.08414 / 1.08414 / 1.08294 / 1.08294 | level_erased low 1.08300 (@19:59) cross (MS-7, MS-8)<br>trend_break down (MS-16)<br>pair_closed 1.08300 / 1.08900 (MS-17, MS-18)<br>internal_fixed 1.08900 @23:19 (MS-16)<br>pair_opened 1.08900 (MS-17)<br>external_moved 1.08294 @02:39 (MS-16)<br>*storage boundary 02-02T12:14 (earliest point of the last 4 closed H1 pairs)* | update `H1:level:20260202T1959:low` @02:39 "H1 low crossed"<br>create `H1:break:20260203T0239:down` @02:39 "trend break H1"<br>create `H1:int:20260202T2319:down` @23:19 "H1 int liq"<br>hide `H1:ext:20260202T2319:up` @02:39 "H1 ext liq"<br>create `H1:ext:20260203T0239:down` @02:39 "H1 ext liq"<br>hide `M5:level:20260202T0459:high` @02:39 "M5 high crossed"<br>hide `M5:level:20260202T0654:low` @02:39 "M5 low crossed"<br>hide `M5:level:20260202T0829:high` @02:39 "M5 high crossed"<br>hide `M5:level:20260202T1019:low` @02:39 "M5 low crossed"<br>hide `M5:int:20260202T0459:down` @02:39 "M5 int liq"<br>hide `M3:level:20260202T0459:high` @02:39 "M3 high crossed"<br>hide `M3:level:20260202T0653:low` @02:39 "M3 low crossed"<br>hide `M3:level:20260202T0826:high` @02:39 "M3 high crossed"<br>hide `M3:level:20260202T1017:low` @02:39 "M3 low crossed"<br>hide `M3:int:20260202T0459:down` @02:39 "M3 int liq" |
| 1175 | 02-03T02:00 | 02:44 | 1.08414 / 1.08414 / 1.08279 / 1.08279 | external_moved 1.08279 @02:44 (MS-13) | hide `H1:ext:20260203T0239:down` @02:44 "H1 ext liq"<br>create `H1:ext:20260203T0244:down` @02:44 "H1 ext liq" |
| 1179 | 02-03T02:00 | 02:49 | 1.08414 / 1.08414 / 1.08264 / 1.08264 | external_moved 1.08264 @02:49 (MS-13) | hide `H1:ext:20260203T0244:down` @02:49 "H1 ext liq"<br>create `H1:ext:20260203T0249:down` @02:49 "H1 ext liq" |
| 1183 | 02-03T02:00 | 02:54 | 1.08414 / 1.08414 / 1.08250 / 1.08250 | external_moved 1.08250 @02:54 (MS-13) | hide `H1:ext:20260203T0249:down` @02:54 "H1 ext liq"<br>create `H1:ext:20260203T0254:down` @02:54 "H1 ext liq" |
| 1249 | 02-03T04:00 | 04:24 | 1.08445 / 1.08520 / 1.08445 / 1.08520 | level_fixed low 1.08250 @02:54 (MS-9, MS-10) | create `H1:level:20260203T0254:low` @02:54 "H1 low" |

## M5: step -> changes and marker events

Steps of this timeframe not listed bring no change and no event.

| step | candle | minute | version O / H / L / C | changes (rule) | marker events |
| --- | --- | --- | --- | --- | --- |
| 80 | 02-02T01:45 | 01:49 | 1.08788 / 1.08788 / 1.08773 / 1.08773 closed | level_fixed high 1.08800 @01:44 (MS-9, MS-10) | create `M5:level:20260202T0144:high` @01:44 "M5 high" |
| 153 | 02-02T03:25 | 03:29 | 1.08512 / 1.08527 / 1.08512 / 1.08527 closed | level_fixed low 1.08500 @03:24 (MS-9, MS-10) | create `M5:level:20260202T0324:low` @03:24 "M5 low" |
| 227 | 02-02T05:05 | 05:09 | 1.08769 / 1.08769 / 1.08754 / 1.08754 closed | level_fixed high 1.08790 @04:59 (MS-9, MS-10) | create `M5:level:20260202T0459:high` @04:59 "M5 high" |
| 289 | 02-02T06:30 | 06:34 | 1.08514 / 1.08514 / 1.08499 / 1.08499 closed | level_erased low 1.08500 (@03:24) cross (MS-7, MS-8)<br>trend_set down (MS-12)<br>external_moved 1.08499 @06:34 (MS-12)<br>internal_fixed 1.08790 @04:59 (MS-12)<br>pair_opened 1.08790 (MS-17) | update `M5:level:20260202T0324:low` @06:34 "M5 low crossed"<br>create `M5:trend:20260202T0634:down` @06:34 "M5 trend down"<br>create `M5:ext:20260202T0634:down` @06:34 "M5 ext liq"<br>create `M5:int:20260202T0459:down` @04:59 "M5 int liq" |
| 293 | 02-02T06:35 | 06:39 | 1.08499 / 1.08499 / 1.08484 / 1.08484 closed | external_moved 1.08499 @06:39 (MS-13)<br>external_moved 1.08484 @06:39 (MS-13) | hide `M5:ext:20260202T0634:down` @06:39 "M5 ext liq"<br>create `M5:ext:20260202T0639:down` @06:39 "M5 ext liq" |
| 296 | 02-02T06:40 | 06:44 | 1.08484 / 1.08484 / 1.08469 / 1.08469 closed | external_moved 1.08484 @06:44 (MS-13)<br>external_moved 1.08469 @06:44 (MS-13) | hide `M5:ext:20260202T0639:down` @06:44 "M5 ext liq"<br>create `M5:ext:20260202T0644:down` @06:44 "M5 ext liq" |
| 300 | 02-02T06:45 | 06:49 | 1.08469 / 1.08469 / 1.08454 / 1.08454 closed | external_moved 1.08469 @06:49 (MS-13)<br>external_moved 1.08454 @06:49 (MS-13) | hide `M5:ext:20260202T0644:down` @06:49 "M5 ext liq"<br>create `M5:ext:20260202T0649:down` @06:49 "M5 ext liq" |
| 304 | 02-02T06:50 | 06:54 | 1.08454 / 1.08459 / 1.08450 / 1.08459 closed | external_moved 1.08450 @06:54 (MS-13) | hide `M5:ext:20260202T0649:down` @06:54 "M5 ext liq"<br>create `M5:ext:20260202T0654:down` @06:54 "M5 ext liq" |
| 307 | 02-02T06:55 | 06:59 | 1.08459 / 1.08474 / 1.08459 / 1.08474 closed | level_fixed low 1.08450 @06:54 (MS-9, MS-10) | create `M5:level:20260202T0654:low` @06:54 "M5 low" |
| 377 | 02-02T08:30 | 08:34 | 1.08718 / 1.08718 / 1.08703 / 1.08703 closed | level_fixed high 1.08730 @08:29 (MS-9, MS-10) | create `M5:level:20260202T0829:high` @08:29 "M5 high" |
| 439 | 02-02T09:55 | 09:59 | 1.08463 / 1.08463 / 1.08448 / 1.08448 closed | level_erased low 1.08450 (@06:54) cross (MS-7, MS-8)<br>external_moved 1.08448 @09:59 (MS-13) | update `M5:level:20260202T0654:low` @09:59 "M5 low crossed"<br>hide `M5:ext:20260202T0654:down` @09:59 "M5 ext liq"<br>create `M5:ext:20260202T0959:down` @09:59 "M5 ext liq" |
| 443 | 02-02T10:00 | 10:04 | 1.08448 / 1.08448 / 1.08433 / 1.08433 closed | external_moved 1.08448 @10:04 (MS-13)<br>external_moved 1.08433 @10:04 (MS-13) | hide `M5:ext:20260202T0959:down` @10:04 "M5 ext liq"<br>create `M5:ext:20260202T1004:down` @10:04 "M5 ext liq" |
| 447 | 02-02T10:05 | 10:09 | 1.08433 / 1.08433 / 1.08418 / 1.08418 closed | external_moved 1.08433 @10:09 (MS-13)<br>external_moved 1.08418 @10:09 (MS-13) | hide `M5:ext:20260202T1004:down` @10:09 "M5 ext liq"<br>create `M5:ext:20260202T1009:down` @10:09 "M5 ext liq" |
| 450 | 02-02T10:10 | 10:14 | 1.08418 / 1.08418 / 1.08403 / 1.08403 closed | external_moved 1.08418 @10:14 (MS-13)<br>external_moved 1.08403 @10:14 (MS-13) | hide `M5:ext:20260202T1009:down` @10:14 "M5 ext liq"<br>create `M5:ext:20260202T1014:down` @10:14 "M5 ext liq" |
| 454 | 02-02T10:15 | 10:19 | 1.08403 / 1.08412 / 1.08400 / 1.08412 closed | external_moved 1.08400 @10:19 (MS-13) | hide `M5:ext:20260202T1014:down` @10:19 "M5 ext liq"<br>create `M5:ext:20260202T1019:down` @10:19 "M5 ext liq" |
| 458 | 02-02T10:20 | 10:24 | 1.08412 / 1.08427 / 1.08412 / 1.08427 closed | level_fixed low 1.08400 @10:19 (MS-9, MS-10) | create `M5:level:20260202T1019:low` @10:19 "M5 low" |
| 535 | 02-02T12:05 | 12:09 | 1.08727 / 1.08742 / 1.08727 / 1.08742 closed | level_erased high 1.08730 (@08:29) cross (MS-7, MS-8)<br>candidate_moved 1.08742 @12:09 (MS-14) | update `M5:level:20260202T0829:high` @12:09 "M5 high crossed"<br>create `M5:cand:20260202T1209:down` @12:09 "M5 candidate" |
| 538 | 02-02T12:10 | 12:14 | 1.08742 / 1.08750 / 1.08742 / 1.08744 closed | candidate_moved 1.08750 @12:14 (MS-14) | hide `M5:cand:20260202T1209:down` @12:14 "M5 candidate"<br>create `M5:cand:20260202T1214:down` @12:14 "M5 candidate" |
| 546 | 02-02T12:20 | 12:24 | 1.08729 / 1.08729 / 1.08714 / 1.08714 closed | level_fixed high 1.08750 @12:14 (MS-9, MS-10) | create `M5:level:20260202T1214:high` @12:14 "M5 high" |
| 623 | 02-02T14:05 | 14:09 | 1.08414 / 1.08414 / 1.08399 / 1.08399 closed | level_erased low 1.08400 (@10:19) cross (MS-7, MS-8)<br>pair_closed 1.08790 / 1.08400 (MS-17, MS-18)<br>internal_fixed 1.08750 @12:14 (MS-15)<br>pair_opened 1.08750 (MS-17)<br>candidate_reset (MS-15)<br>external_moved 1.08399 @14:09 (MS-15) | update `M5:level:20260202T1019:low` @14:09 "M5 low crossed"<br>create `M5:int:20260202T1214:down` @12:14 "M5 int liq"<br>hide `M5:cand:20260202T1214:down` @14:09 "M5 candidate"<br>hide `M5:ext:20260202T1019:down` @14:09 "M5 ext liq"<br>create `M5:ext:20260202T1409:down` @14:09 "M5 ext liq" |
| 626 | 02-02T14:10 | 14:14 | 1.08399 / 1.08399 / 1.08384 / 1.08384 closed | external_moved 1.08399 @14:14 (MS-13)<br>external_moved 1.08384 @14:14 (MS-13) | hide `M5:ext:20260202T1409:down` @14:14 "M5 ext liq"<br>create `M5:ext:20260202T1414:down` @14:14 "M5 ext liq" |
| 630 | 02-02T14:15 | 14:19 | 1.08384 / 1.08389 / 1.08380 / 1.08389 closed | external_moved 1.08380 @14:19 (MS-13) | hide `M5:ext:20260202T1414:down` @14:19 "M5 ext liq"<br>create `M5:ext:20260202T1419:down` @14:19 "M5 ext liq" |
| 634 | 02-02T14:20 | 14:24 | 1.08389 / 1.08404 / 1.08389 / 1.08404 closed | level_fixed low 1.08380 @14:19 (MS-9, MS-10) | create `M5:level:20260202T1419:low` @14:19 "M5 low" |
| 722 | 02-02T16:20 | 16:24 | 1.08749 / 1.08764 / 1.08749 / 1.08764 closed | level_erased high 1.08750 (@12:14) cross (MS-7, MS-8)<br>trend_break up (MS-16)<br>pair_closed 1.08750 / 1.08380 (MS-17, MS-18)<br>internal_fixed 1.08380 @14:19 (MS-16)<br>pair_opened 1.08380 (MS-17)<br>external_moved 1.08764 @16:24 (MS-16) | update `M5:level:20260202T1214:high` @16:24 "M5 high crossed"<br>create `M5:break:20260202T1624:up` @16:24 "trend break M5"<br>create `M5:int:20260202T1419:up` @14:19 "M5 int liq"<br>hide `M5:ext:20260202T1419:down` @16:24 "M5 ext liq"<br>create `M5:ext:20260202T1624:up` @16:24 "M5 ext liq" |
| 725 | 02-02T16:25 | 16:29 | 1.08764 / 1.08779 / 1.08764 / 1.08779 closed | external_moved 1.08764 @16:29 (MS-13)<br>external_moved 1.08779 @16:29 (MS-13) | hide `M5:ext:20260202T1624:up` @16:29 "M5 ext liq"<br>create `M5:ext:20260202T1629:up` @16:29 "M5 ext liq" |
| 729 | 02-02T16:30 | 16:34 | 1.08779 / 1.08794 / 1.08779 / 1.08794 closed | external_moved 1.08779 @16:34 (MS-13)<br>level_erased high 1.08790 (@04:59) cross (MS-7, MS-8)<br>external_moved 1.08794 @16:34 (MS-13) | hide `M5:ext:20260202T1629:up` @16:34 "M5 ext liq"<br>create `M5:ext:20260202T1634:up` @16:34 "M5 ext liq"<br>update `M5:level:20260202T0459:high` @16:34 "M5 high crossed" |
| 733 | 02-02T16:35 | 16:39 | 1.08794 / 1.08809 / 1.08794 / 1.08809 closed | external_moved 1.08794 @16:39 (MS-13)<br>level_erased high 1.08800 (@01:44) cross (MS-7, MS-8)<br>external_moved 1.08809 @16:39 (MS-13) | hide `M5:ext:20260202T1634:up` @16:39 "M5 ext liq"<br>create `M5:ext:20260202T1639:up` @16:39 "M5 ext liq"<br>update `M5:level:20260202T0144:high` @16:39 "M5 high crossed" |
| 736 | 02-02T16:40 | 16:44 | 1.08809 / 1.08824 / 1.08809 / 1.08824 closed | external_moved 1.08809 @16:44 (MS-13)<br>external_moved 1.08824 @16:44 (MS-13) | hide `M5:ext:20260202T1639:up` @16:44 "M5 ext liq"<br>create `M5:ext:20260202T1644:up` @16:44 "M5 ext liq" |
| 740 | 02-02T16:45 | 16:49 | 1.08824 / 1.08839 / 1.08824 / 1.08839 closed | external_moved 1.08824 @16:49 (MS-13)<br>external_moved 1.08839 @16:49 (MS-13) | hide `M5:ext:20260202T1644:up` @16:49 "M5 ext liq"<br>create `M5:ext:20260202T1649:up` @16:49 "M5 ext liq" |
| 744 | 02-02T16:50 | 16:54 | 1.08839 / 1.08850 / 1.08839 / 1.08847 closed | external_moved 1.08839 @16:54 (MS-13)<br>external_moved 1.08850 @16:54 (MS-13) | hide `M5:ext:20260202T1649:up` @16:54 "M5 ext liq"<br>create `M5:ext:20260202T1654:up` @16:54 "M5 ext liq" |
| 751 | 02-02T17:00 | 17:04 | 1.08832 / 1.08832 / 1.08817 / 1.08817 closed | level_fixed high 1.08850 @16:54 (MS-9, MS-10) | create `M5:level:20260202T1654:high` @16:54 "M5 high" |
| 861 | 02-02T19:30 | 19:34 | 1.08382 / 1.08382 / 1.08367 / 1.08367 closed | level_erased low 1.08380 (@14:19) cross (MS-7, MS-8)<br>trend_break down (MS-16)<br>pair_closed 1.08380 / 1.08850 (MS-17, MS-18)<br>internal_fixed 1.08850 @16:54 (MS-16)<br>pair_opened 1.08850 (MS-17)<br>external_moved 1.08367 @19:34 (MS-16) | update `M5:level:20260202T1419:low` @19:34 "M5 low crossed"<br>create `M5:break:20260202T1934:down` @19:34 "trend break M5"<br>create `M5:int:20260202T1654:down` @16:54 "M5 int liq"<br>hide `M5:ext:20260202T1654:up` @19:34 "M5 ext liq"<br>create `M5:ext:20260202T1934:down` @19:34 "M5 ext liq" |
| 865 | 02-02T19:35 | 19:39 | 1.08367 / 1.08367 / 1.08352 / 1.08352 closed | external_moved 1.08367 @19:39 (MS-13)<br>external_moved 1.08352 @19:39 (MS-13) | hide `M5:ext:20260202T1934:down` @19:39 "M5 ext liq"<br>create `M5:ext:20260202T1939:down` @19:39 "M5 ext liq" |
| 868 | 02-02T19:40 | 19:44 | 1.08352 / 1.08352 / 1.08337 / 1.08337 closed | external_moved 1.08352 @19:44 (MS-13)<br>external_moved 1.08337 @19:44 (MS-13) | hide `M5:ext:20260202T1939:down` @19:44 "M5 ext liq"<br>create `M5:ext:20260202T1944:down` @19:44 "M5 ext liq" |
| 872 | 02-02T19:45 | 19:49 | 1.08337 / 1.08337 / 1.08322 / 1.08322 closed | external_moved 1.08337 @19:49 (MS-13)<br>external_moved 1.08322 @19:49 (MS-13) | hide `M5:ext:20260202T1944:down` @19:49 "M5 ext liq"<br>create `M5:ext:20260202T1949:down` @19:49 "M5 ext liq" |
| 876 | 02-02T19:50 | 19:54 | 1.08322 / 1.08322 / 1.08307 / 1.08307 closed | external_moved 1.08322 @19:54 (MS-13)<br>external_moved 1.08307 @19:54 (MS-13) | hide `M5:ext:20260202T1949:down` @19:54 "M5 ext liq"<br>create `M5:ext:20260202T1954:down` @19:54 "M5 ext liq" |
| 879 | 02-02T19:55 | 19:59 | 1.08307 / 1.08307 / 1.08300 / 1.08306 closed | external_moved 1.08300 @19:59 (MS-13) | hide `M5:ext:20260202T1954:down` @19:59 "M5 ext liq"<br>create `M5:ext:20260202T1959:down` @19:59 "M5 ext liq" |
| 887 | 02-02T20:05 | 20:09 | 1.08321 / 1.08336 / 1.08321 / 1.08336 closed | level_fixed low 1.08300 @19:59 (MS-9, MS-10) | create `M5:level:20260202T1959:low` @19:59 "M5 low" |
| 1015 | 02-02T23:00 | 23:04 | 1.08846 / 1.08861 / 1.08846 / 1.08861 closed | level_erased high 1.08850 (@16:54) cross (MS-7, MS-8)<br>trend_break up (MS-16)<br>pair_closed 1.08850 / 1.08300 (MS-17, MS-18)<br>internal_fixed 1.08300 @19:59 (MS-16)<br>pair_opened 1.08300 (MS-17)<br>external_moved 1.08861 @23:04 (MS-16) | update `M5:level:20260202T1654:high` @23:04 "M5 high crossed"<br>create `M5:break:20260202T2304:up` @23:04 "trend break M5"<br>create `M5:int:20260202T1959:up` @19:59 "M5 int liq"<br>hide `M5:ext:20260202T1959:down` @23:04 "M5 ext liq"<br>create `M5:ext:20260202T2304:up` @23:04 "M5 ext liq" |
| 1019 | 02-02T23:05 | 23:09 | 1.08861 / 1.08876 / 1.08861 / 1.08876 closed | external_moved 1.08861 @23:09 (MS-13)<br>external_moved 1.08876 @23:09 (MS-13) | hide `M5:ext:20260202T2304:up` @23:09 "M5 ext liq"<br>create `M5:ext:20260202T2309:up` @23:09 "M5 ext liq" |
| 1022 | 02-02T23:10 | 23:14 | 1.08876 / 1.08891 / 1.08876 / 1.08891 closed | external_moved 1.08876 @23:14 (MS-13)<br>external_moved 1.08891 @23:14 (MS-13) | hide `M5:ext:20260202T2309:up` @23:14 "M5 ext liq"<br>create `M5:ext:20260202T2314:up` @23:14 "M5 ext liq" |
| 1026 | 02-02T23:15 | 23:19 | 1.08891 / 1.08900 / 1.08891 / 1.08894 closed | external_moved 1.08900 @23:19 (MS-13) | hide `M5:ext:20260202T2314:up` @23:19 "M5 ext liq"<br>create `M5:ext:20260202T2319:up` @23:19 "M5 ext liq" |
| 1033 | 02-02T23:25 | 23:29 | 1.08879 / 1.08879 / 1.08864 / 1.08864 closed | level_fixed high 1.08900 @23:19 (MS-9, MS-10) | create `M5:level:20260202T2319:high` @23:19 "M5 high" |
| 1173 | 02-03T02:35 | 02:39 | 1.08309 / 1.08309 / 1.08294 / 1.08294 closed | level_erased low 1.08300 (@19:59) cross (MS-7, MS-8)<br>trend_break down (MS-16)<br>pair_closed 1.08300 / 1.08900 (MS-17, MS-18)<br>internal_fixed 1.08900 @23:19 (MS-16)<br>pair_opened 1.08900 (MS-17)<br>external_moved 1.08294 @02:39 (MS-16) | update `M5:level:20260202T1959:low` @02:39 "M5 low crossed"<br>create `M5:break:20260203T0239:down` @02:39 "trend break M5"<br>create `M5:int:20260202T2319:down` @23:19 "M5 int liq"<br>hide `M5:ext:20260202T2319:up` @02:39 "M5 ext liq"<br>create `M5:ext:20260203T0239:down` @02:39 "M5 ext liq" |
| 1176 | 02-03T02:40 | 02:44 | 1.08294 / 1.08294 / 1.08279 / 1.08279 closed | external_moved 1.08294 @02:44 (MS-13)<br>external_moved 1.08279 @02:44 (MS-13) | hide `M5:ext:20260203T0239:down` @02:44 "M5 ext liq"<br>create `M5:ext:20260203T0244:down` @02:44 "M5 ext liq" |
| 1180 | 02-03T02:45 | 02:49 | 1.08279 / 1.08279 / 1.08264 / 1.08264 closed | external_moved 1.08279 @02:49 (MS-13)<br>external_moved 1.08264 @02:49 (MS-13) | hide `M5:ext:20260203T0244:down` @02:49 "M5 ext liq"<br>create `M5:ext:20260203T0249:down` @02:49 "M5 ext liq" |
| 1184 | 02-03T02:50 | 02:54 | 1.08264 / 1.08264 / 1.08250 / 1.08250 closed | external_moved 1.08264 @02:54 (MS-13)<br>external_moved 1.08250 @02:54 (MS-13) | hide `M5:ext:20260203T0249:down` @02:54 "M5 ext liq"<br>create `M5:ext:20260203T0254:down` @02:54 "M5 ext liq" |
| 1187 | 02-03T02:55 | 02:59 | 1.08250 / 1.08265 / 1.08250 / 1.08265 closed | external_moved 1.08250 @02:59 (MS-13) | hide `M5:ext:20260203T0254:down` @02:59 "M5 ext liq"<br>create `M5:ext:20260203T0259:down` @02:59 "M5 ext liq" |
| 1191 | 02-03T03:00 | 03:04 | 1.08265 / 1.08280 / 1.08265 / 1.08280 closed | level_fixed low 1.08250 @02:59 (MS-9, MS-10) | create `M5:level:20260203T0259:low` @02:59 "M5 low" |

## M3: step -> changes and marker events

Steps of this timeframe not listed bring no change and no event.

| step | candle | minute | version O / H / L / C | changes (rule) | marker events |
| --- | --- | --- | --- | --- | --- |
| 78 | 02-02T01:45 | 01:47 | 1.08788 / 1.08788 / 1.08779 / 1.08779 closed | level_fixed high 1.08800 @01:41 (MS-9, MS-10) | create `M3:level:20260202T0141:high` @01:41 "M3 high" |
| 151 | 02-02T03:24 | 03:26 | 1.08509 / 1.08518 / 1.08509 / 1.08518 closed | level_fixed low 1.08500 @03:23 (MS-9, MS-10) | create `M3:level:20260202T0323:low` @03:23 "M3 low" |
| 221 | 02-02T05:00 | 05:02 | 1.08784 / 1.08784 / 1.08775 / 1.08775 closed | level_fixed high 1.08790 @04:59 (MS-9, MS-10) | create `M3:level:20260202T0459:high` @04:59 "M3 high" |
| 290 | 02-02T06:33 | 06:35 | 1.08505 / 1.08505 / 1.08496 / 1.08496 closed | level_erased low 1.08500 (@03:23) cross (MS-7, MS-8)<br>trend_set down (MS-12)<br>external_moved 1.08496 @06:35 (MS-12)<br>internal_fixed 1.08790 @04:59 (MS-12)<br>pair_opened 1.08790 (MS-17) | update `M3:level:20260202T0323:low` @06:35 "M3 low crossed"<br>create `M3:trend:20260202T0635:down` @06:35 "M3 trend down"<br>create `M3:ext:20260202T0635:down` @06:35 "M3 ext liq"<br>create `M3:int:20260202T0459:down` @04:59 "M3 int liq" |
| 291 | 02-02T06:36 | 06:38 | 1.08496 / 1.08496 / 1.08487 / 1.08487 closed | external_moved 1.08496 @06:38 (MS-13)<br>external_moved 1.08487 @06:38 (MS-13) | hide `M3:ext:20260202T0635:down` @06:38 "M3 ext liq"<br>create `M3:ext:20260202T0638:down` @06:38 "M3 ext liq" |
| 294 | 02-02T06:39 | 06:41 | 1.08487 / 1.08487 / 1.08478 / 1.08478 closed | external_moved 1.08487 @06:41 (MS-13)<br>external_moved 1.08478 @06:41 (MS-13) | hide `M3:ext:20260202T0638:down` @06:41 "M3 ext liq"<br>create `M3:ext:20260202T0641:down` @06:41 "M3 ext liq" |
| 297 | 02-02T06:42 | 06:44 | 1.08478 / 1.08478 / 1.08469 / 1.08469 closed | external_moved 1.08478 @06:44 (MS-13)<br>external_moved 1.08469 @06:44 (MS-13) | hide `M3:ext:20260202T0641:down` @06:44 "M3 ext liq"<br>create `M3:ext:20260202T0644:down` @06:44 "M3 ext liq" |
| 298 | 02-02T06:45 | 06:47 | 1.08469 / 1.08469 / 1.08460 / 1.08460 closed | external_moved 1.08469 @06:47 (MS-13)<br>external_moved 1.08460 @06:47 (MS-13) | hide `M3:ext:20260202T0644:down` @06:47 "M3 ext liq"<br>create `M3:ext:20260202T0647:down` @06:47 "M3 ext liq" |
| 301 | 02-02T06:48 | 06:50 | 1.08460 / 1.08460 / 1.08451 / 1.08451 closed | external_moved 1.08460 @06:50 (MS-13)<br>external_moved 1.08451 @06:50 (MS-13) | hide `M3:ext:20260202T0647:down` @06:50 "M3 ext liq"<br>create `M3:ext:20260202T0650:down` @06:50 "M3 ext liq" |
| 302 | 02-02T06:51 | 06:53 | 1.08451 / 1.08456 / 1.08450 / 1.08456 closed | external_moved 1.08450 @06:53 (MS-13) | hide `M3:ext:20260202T0650:down` @06:53 "M3 ext liq"<br>create `M3:ext:20260202T0653:down` @06:53 "M3 ext liq" |
| 305 | 02-02T06:54 | 06:56 | 1.08456 / 1.08465 / 1.08456 / 1.08465 closed | level_fixed low 1.08450 @06:53 (MS-9, MS-10) | create `M3:level:20260202T0653:low` @06:53 "M3 low" |
| 375 | 02-02T08:30 | 08:32 | 1.08718 / 1.08718 / 1.08709 / 1.08709 closed | level_fixed high 1.08730 @08:26 (MS-9, MS-10) | create `M3:level:20260202T0826:high` @08:26 "M3 high" |
| 440 | 02-02T09:57 | 09:59 | 1.08457 / 1.08457 / 1.08448 / 1.08448 closed | level_erased low 1.08450 (@06:53) cross (MS-7, MS-8)<br>external_moved 1.08448 @09:59 (MS-13) | update `M3:level:20260202T0653:low` @09:59 "M3 low crossed"<br>hide `M3:ext:20260202T0653:down` @09:59 "M3 ext liq"<br>create `M3:ext:20260202T0959:down` @09:59 "M3 ext liq" |
| 441 | 02-02T10:00 | 10:02 | 1.08448 / 1.08448 / 1.08439 / 1.08439 closed | external_moved 1.08448 @10:02 (MS-13)<br>external_moved 1.08439 @10:02 (MS-13) | hide `M3:ext:20260202T0959:down` @10:02 "M3 ext liq"<br>create `M3:ext:20260202T1002:down` @10:02 "M3 ext liq" |
| 444 | 02-02T10:03 | 10:05 | 1.08439 / 1.08439 / 1.08430 / 1.08430 closed | external_moved 1.08439 @10:05 (MS-13)<br>external_moved 1.08430 @10:05 (MS-13) | hide `M3:ext:20260202T1002:down` @10:05 "M3 ext liq"<br>create `M3:ext:20260202T1005:down` @10:05 "M3 ext liq" |
| 445 | 02-02T10:06 | 10:08 | 1.08430 / 1.08430 / 1.08421 / 1.08421 closed | external_moved 1.08430 @10:08 (MS-13)<br>external_moved 1.08421 @10:08 (MS-13) | hide `M3:ext:20260202T1005:down` @10:08 "M3 ext liq"<br>create `M3:ext:20260202T1008:down` @10:08 "M3 ext liq" |
| 448 | 02-02T10:09 | 10:11 | 1.08421 / 1.08421 / 1.08412 / 1.08412 closed | external_moved 1.08421 @10:11 (MS-13)<br>external_moved 1.08412 @10:11 (MS-13) | hide `M3:ext:20260202T1008:down` @10:11 "M3 ext liq"<br>create `M3:ext:20260202T1011:down` @10:11 "M3 ext liq" |
| 451 | 02-02T10:12 | 10:14 | 1.08412 / 1.08412 / 1.08403 / 1.08403 closed | external_moved 1.08412 @10:14 (MS-13)<br>external_moved 1.08403 @10:14 (MS-13) | hide `M3:ext:20260202T1011:down` @10:14 "M3 ext liq"<br>create `M3:ext:20260202T1014:down` @10:14 "M3 ext liq" |
| 452 | 02-02T10:15 | 10:17 | 1.08403 / 1.08406 / 1.08400 / 1.08406 closed | external_moved 1.08400 @10:17 (MS-13) | hide `M3:ext:20260202T1014:down` @10:17 "M3 ext liq"<br>create `M3:ext:20260202T1017:down` @10:17 "M3 ext liq" |
| 455 | 02-02T10:18 | 10:20 | 1.08406 / 1.08415 / 1.08406 / 1.08415 closed | level_fixed low 1.08400 @10:17 (MS-9, MS-10) | create `M3:level:20260202T1017:low` @10:17 "M3 low" |
| 532 | 02-02T12:03 | 12:05 | 1.08721 / 1.08730 / 1.08721 / 1.08730 closed | level_erased high 1.08730 (@08:26) touch (MS-7, MS-8)<br>candidate_moved 1.08730 @12:05 (MS-14) | update `M3:level:20260202T0826:high` @12:05 "M3 high touched"<br>create `M3:cand:20260202T1205:down` @12:05 "M3 candidate" |
| 533 | 02-02T12:06 | 12:08 | 1.08730 / 1.08739 / 1.08730 / 1.08739 closed | candidate_moved 1.08730 @12:08 (MS-14)<br>erase_kind_changed high 1.08730 (@08:26) cross (MS-8)<br>candidate_moved 1.08739 @12:08 (MS-14) | hide `M3:cand:20260202T1205:down` @12:08 "M3 candidate"<br>create `M3:cand:20260202T1208:down` @12:08 "M3 candidate"<br>update `M3:level:20260202T0826:high` @12:08 "M3 high crossed" |
| 536 | 02-02T12:09 | 12:11 | 1.08739 / 1.08748 / 1.08739 / 1.08748 closed | candidate_moved 1.08739 @12:11 (MS-14)<br>candidate_moved 1.08748 @12:11 (MS-14) | hide `M3:cand:20260202T1208:down` @12:11 "M3 candidate"<br>create `M3:cand:20260202T1211:down` @12:11 "M3 candidate" |
| 539 | 02-02T12:12 | 12:14 | 1.08748 / 1.08750 / 1.08744 / 1.08744 closed | candidate_moved 1.08750 @12:14 (MS-14) | hide `M3:cand:20260202T1211:down` @12:14 "M3 candidate"<br>create `M3:cand:20260202T1214:down` @12:14 "M3 candidate" |
| 540 | 02-02T12:15 | 12:17 | 1.08744 / 1.08744 / 1.08735 / 1.08735 closed | level_fixed high 1.08750 @12:14 (MS-9, MS-10) | create `M3:level:20260202T1214:high` @12:14 "M3 high" |
| 624 | 02-02T14:09 | 14:11 | 1.08402 / 1.08402 / 1.08393 / 1.08393 closed | level_erased low 1.08400 (@10:17) cross (MS-7, MS-8)<br>pair_closed 1.08790 / 1.08400 (MS-17, MS-18)<br>internal_fixed 1.08750 @12:14 (MS-15)<br>pair_opened 1.08750 (MS-17)<br>candidate_reset (MS-15)<br>external_moved 1.08393 @14:11 (MS-15) | update `M3:level:20260202T1017:low` @14:11 "M3 low crossed"<br>create `M3:int:20260202T1214:down` @12:14 "M3 int liq"<br>hide `M3:cand:20260202T1214:down` @14:11 "M3 candidate"<br>hide `M3:ext:20260202T1017:down` @14:11 "M3 ext liq"<br>create `M3:ext:20260202T1411:down` @14:11 "M3 ext liq" |
| 627 | 02-02T14:12 | 14:14 | 1.08393 / 1.08393 / 1.08384 / 1.08384 closed | external_moved 1.08393 @14:14 (MS-13)<br>external_moved 1.08384 @14:14 (MS-13) | hide `M3:ext:20260202T1411:down` @14:14 "M3 ext liq"<br>create `M3:ext:20260202T1414:down` @14:14 "M3 ext liq" |
| 628 | 02-02T14:15 | 14:17 | 1.08384 / 1.08384 / 1.08380 / 1.08383 closed | external_moved 1.08380 @14:17 (MS-13) | hide `M3:ext:20260202T1414:down` @14:17 "M3 ext liq"<br>create `M3:ext:20260202T1417:down` @14:17 "M3 ext liq" |
| 632 | 02-02T14:21 | 14:23 | 1.08392 / 1.08401 / 1.08392 / 1.08401 closed | level_fixed low 1.08380 @14:17 (MS-9, MS-10) | create `M3:level:20260202T1417:low` @14:17 "M3 low" |
| 719 | 02-02T16:18 | 16:20 | 1.08743 / 1.08752 / 1.08743 / 1.08752 closed | level_erased high 1.08750 (@12:14) cross (MS-7, MS-8)<br>trend_break up (MS-16)<br>pair_closed 1.08750 / 1.08380 (MS-17, MS-18)<br>internal_fixed 1.08380 @14:17 (MS-16)<br>pair_opened 1.08380 (MS-17)<br>external_moved 1.08752 @16:20 (MS-16) | update `M3:level:20260202T1214:high` @16:20 "M3 high crossed"<br>create `M3:break:20260202T1620:up` @16:20 "trend break M3"<br>create `M3:int:20260202T1417:up` @14:17 "M3 int liq"<br>hide `M3:ext:20260202T1417:down` @16:20 "M3 ext liq"<br>create `M3:ext:20260202T1620:up` @16:20 "M3 ext liq" |
| 720 | 02-02T16:21 | 16:23 | 1.08752 / 1.08761 / 1.08752 / 1.08761 closed | external_moved 1.08752 @16:23 (MS-13)<br>external_moved 1.08761 @16:23 (MS-13) | hide `M3:ext:20260202T1620:up` @16:23 "M3 ext liq"<br>create `M3:ext:20260202T1623:up` @16:23 "M3 ext liq" |
| 723 | 02-02T16:24 | 16:26 | 1.08761 / 1.08770 / 1.08761 / 1.08770 closed | external_moved 1.08761 @16:26 (MS-13)<br>external_moved 1.08770 @16:26 (MS-13) | hide `M3:ext:20260202T1623:up` @16:26 "M3 ext liq"<br>create `M3:ext:20260202T1626:up` @16:26 "M3 ext liq" |
| 726 | 02-02T16:27 | 16:29 | 1.08770 / 1.08779 / 1.08770 / 1.08779 closed | external_moved 1.08770 @16:29 (MS-13)<br>external_moved 1.08779 @16:29 (MS-13) | hide `M3:ext:20260202T1626:up` @16:29 "M3 ext liq"<br>create `M3:ext:20260202T1629:up` @16:29 "M3 ext liq" |
| 727 | 02-02T16:30 | 16:32 | 1.08779 / 1.08788 / 1.08779 / 1.08788 closed | external_moved 1.08779 @16:32 (MS-13)<br>external_moved 1.08788 @16:32 (MS-13) | hide `M3:ext:20260202T1629:up` @16:32 "M3 ext liq"<br>create `M3:ext:20260202T1632:up` @16:32 "M3 ext liq" |
| 730 | 02-02T16:33 | 16:35 | 1.08788 / 1.08797 / 1.08788 / 1.08797 closed | external_moved 1.08788 @16:35 (MS-13)<br>level_erased high 1.08790 (@04:59) cross (MS-7, MS-8)<br>external_moved 1.08797 @16:35 (MS-13) | hide `M3:ext:20260202T1632:up` @16:35 "M3 ext liq"<br>create `M3:ext:20260202T1635:up` @16:35 "M3 ext liq"<br>update `M3:level:20260202T0459:high` @16:35 "M3 high crossed" |
| 731 | 02-02T16:36 | 16:38 | 1.08797 / 1.08806 / 1.08797 / 1.08806 closed | external_moved 1.08797 @16:38 (MS-13)<br>level_erased high 1.08800 (@01:41) cross (MS-7, MS-8)<br>external_moved 1.08806 @16:38 (MS-13) | hide `M3:ext:20260202T1635:up` @16:38 "M3 ext liq"<br>create `M3:ext:20260202T1638:up` @16:38 "M3 ext liq"<br>update `M3:level:20260202T0141:high` @16:38 "M3 high crossed" |
| 734 | 02-02T16:39 | 16:41 | 1.08806 / 1.08815 / 1.08806 / 1.08815 closed | external_moved 1.08806 @16:41 (MS-13)<br>external_moved 1.08815 @16:41 (MS-13) | hide `M3:ext:20260202T1638:up` @16:41 "M3 ext liq"<br>create `M3:ext:20260202T1641:up` @16:41 "M3 ext liq" |
| 737 | 02-02T16:42 | 16:44 | 1.08815 / 1.08824 / 1.08815 / 1.08824 closed | external_moved 1.08815 @16:44 (MS-13)<br>external_moved 1.08824 @16:44 (MS-13) | hide `M3:ext:20260202T1641:up` @16:44 "M3 ext liq"<br>create `M3:ext:20260202T1644:up` @16:44 "M3 ext liq" |
| 738 | 02-02T16:45 | 16:47 | 1.08824 / 1.08833 / 1.08824 / 1.08833 closed | external_moved 1.08824 @16:47 (MS-13)<br>external_moved 1.08833 @16:47 (MS-13) | hide `M3:ext:20260202T1644:up` @16:47 "M3 ext liq"<br>create `M3:ext:20260202T1647:up` @16:47 "M3 ext liq" |
| 741 | 02-02T16:48 | 16:50 | 1.08833 / 1.08842 / 1.08833 / 1.08842 closed | external_moved 1.08833 @16:50 (MS-13)<br>external_moved 1.08842 @16:50 (MS-13) | hide `M3:ext:20260202T1647:up` @16:50 "M3 ext liq"<br>create `M3:ext:20260202T1650:up` @16:50 "M3 ext liq" |
| 742 | 02-02T16:51 | 16:53 | 1.08842 / 1.08850 / 1.08842 / 1.08850 closed | external_moved 1.08842 @16:53 (MS-13)<br>external_moved 1.08850 @16:53 (MS-13) | hide `M3:ext:20260202T1650:up` @16:53 "M3 ext liq"<br>create `M3:ext:20260202T1653:up` @16:53 "M3 ext liq" |
| 745 | 02-02T16:54 | 16:56 | 1.08850 / 1.08850 / 1.08841 / 1.08841 closed | external_moved 1.08850 @16:56 (MS-13) | hide `M3:ext:20260202T1653:up` @16:56 "M3 ext liq"<br>create `M3:ext:20260202T1656:up` @16:56 "M3 ext liq" |
| 748 | 02-02T16:57 | 16:59 | 1.08841 / 1.08841 / 1.08832 / 1.08832 closed | level_fixed high 1.08850 @16:56 (MS-9, MS-10) | create `M3:level:20260202T1656:high` @16:56 "M3 high" |
| 859 | 02-02T19:30 | 19:32 | 1.08382 / 1.08382 / 1.08373 / 1.08373 closed | level_erased low 1.08380 (@14:17) cross (MS-7, MS-8)<br>trend_break down (MS-16)<br>pair_closed 1.08380 / 1.08850 (MS-17, MS-18)<br>internal_fixed 1.08850 @16:56 (MS-16)<br>pair_opened 1.08850 (MS-17)<br>external_moved 1.08373 @19:32 (MS-16) | update `M3:level:20260202T1417:low` @19:32 "M3 low crossed"<br>create `M3:break:20260202T1932:down` @19:32 "trend break M3"<br>create `M3:int:20260202T1656:down` @16:56 "M3 int liq"<br>hide `M3:ext:20260202T1656:up` @19:32 "M3 ext liq"<br>create `M3:ext:20260202T1932:down` @19:32 "M3 ext liq" |
| 862 | 02-02T19:33 | 19:35 | 1.08373 / 1.08373 / 1.08364 / 1.08364 closed | external_moved 1.08373 @19:35 (MS-13)<br>external_moved 1.08364 @19:35 (MS-13) | hide `M3:ext:20260202T1932:down` @19:35 "M3 ext liq"<br>create `M3:ext:20260202T1935:down` @19:35 "M3 ext liq" |
| 863 | 02-02T19:36 | 19:38 | 1.08364 / 1.08364 / 1.08355 / 1.08355 closed | external_moved 1.08364 @19:38 (MS-13)<br>external_moved 1.08355 @19:38 (MS-13) | hide `M3:ext:20260202T1935:down` @19:38 "M3 ext liq"<br>create `M3:ext:20260202T1938:down` @19:38 "M3 ext liq" |
| 866 | 02-02T19:39 | 19:41 | 1.08355 / 1.08355 / 1.08346 / 1.08346 closed | external_moved 1.08355 @19:41 (MS-13)<br>external_moved 1.08346 @19:41 (MS-13) | hide `M3:ext:20260202T1938:down` @19:41 "M3 ext liq"<br>create `M3:ext:20260202T1941:down` @19:41 "M3 ext liq" |
| 869 | 02-02T19:42 | 19:44 | 1.08346 / 1.08346 / 1.08337 / 1.08337 closed | external_moved 1.08346 @19:44 (MS-13)<br>external_moved 1.08337 @19:44 (MS-13) | hide `M3:ext:20260202T1941:down` @19:44 "M3 ext liq"<br>create `M3:ext:20260202T1944:down` @19:44 "M3 ext liq" |
| 870 | 02-02T19:45 | 19:47 | 1.08337 / 1.08337 / 1.08328 / 1.08328 closed | external_moved 1.08337 @19:47 (MS-13)<br>external_moved 1.08328 @19:47 (MS-13) | hide `M3:ext:20260202T1944:down` @19:47 "M3 ext liq"<br>create `M3:ext:20260202T1947:down` @19:47 "M3 ext liq" |
| 873 | 02-02T19:48 | 19:50 | 1.08328 / 1.08328 / 1.08319 / 1.08319 closed | external_moved 1.08328 @19:50 (MS-13)<br>external_moved 1.08319 @19:50 (MS-13) | hide `M3:ext:20260202T1947:down` @19:50 "M3 ext liq"<br>create `M3:ext:20260202T1950:down` @19:50 "M3 ext liq" |
| 874 | 02-02T19:51 | 19:53 | 1.08319 / 1.08319 / 1.08310 / 1.08310 closed | external_moved 1.08319 @19:53 (MS-13)<br>external_moved 1.08310 @19:53 (MS-13) | hide `M3:ext:20260202T1950:down` @19:53 "M3 ext liq"<br>create `M3:ext:20260202T1953:down` @19:53 "M3 ext liq" |
| 877 | 02-02T19:54 | 19:56 | 1.08310 / 1.08310 / 1.08301 / 1.08301 closed | external_moved 1.08310 @19:56 (MS-13)<br>external_moved 1.08301 @19:56 (MS-13) | hide `M3:ext:20260202T1953:down` @19:56 "M3 ext liq"<br>create `M3:ext:20260202T1956:down` @19:56 "M3 ext liq" |
| 880 | 02-02T19:57 | 19:59 | 1.08301 / 1.08306 / 1.08300 / 1.08306 closed | external_moved 1.08300 @19:59 (MS-13) | hide `M3:ext:20260202T1956:down` @19:59 "M3 ext liq"<br>create `M3:ext:20260202T1959:down` @19:59 "M3 ext liq" |
| 881 | 02-02T20:00 | 20:02 | 1.08306 / 1.08315 / 1.08306 / 1.08315 closed | level_fixed low 1.08300 @19:59 (MS-9, MS-10) | create `M3:level:20260202T1959:low` @19:59 "M3 low" |
| 1013 | 02-02T23:00 | 23:02 | 1.08846 / 1.08855 / 1.08846 / 1.08855 closed | level_erased high 1.08850 (@16:56) cross (MS-7, MS-8)<br>trend_break up (MS-16)<br>pair_closed 1.08850 / 1.08300 (MS-17, MS-18)<br>internal_fixed 1.08300 @19:59 (MS-16)<br>pair_opened 1.08300 (MS-17)<br>external_moved 1.08855 @23:02 (MS-16) | update `M3:level:20260202T1656:high` @23:02 "M3 high crossed"<br>create `M3:break:20260202T2302:up` @23:02 "trend break M3"<br>create `M3:int:20260202T1959:up` @19:59 "M3 int liq"<br>hide `M3:ext:20260202T1959:down` @23:02 "M3 ext liq"<br>create `M3:ext:20260202T2302:up` @23:02 "M3 ext liq" |
| 1016 | 02-02T23:03 | 23:05 | 1.08855 / 1.08864 / 1.08855 / 1.08864 closed | external_moved 1.08855 @23:05 (MS-13)<br>external_moved 1.08864 @23:05 (MS-13) | hide `M3:ext:20260202T2302:up` @23:05 "M3 ext liq"<br>create `M3:ext:20260202T2305:up` @23:05 "M3 ext liq" |
| 1017 | 02-02T23:06 | 23:08 | 1.08864 / 1.08873 / 1.08864 / 1.08873 closed | external_moved 1.08864 @23:08 (MS-13)<br>external_moved 1.08873 @23:08 (MS-13) | hide `M3:ext:20260202T2305:up` @23:08 "M3 ext liq"<br>create `M3:ext:20260202T2308:up` @23:08 "M3 ext liq" |
| 1020 | 02-02T23:09 | 23:11 | 1.08873 / 1.08882 / 1.08873 / 1.08882 closed | external_moved 1.08873 @23:11 (MS-13)<br>external_moved 1.08882 @23:11 (MS-13) | hide `M3:ext:20260202T2308:up` @23:11 "M3 ext liq"<br>create `M3:ext:20260202T2311:up` @23:11 "M3 ext liq" |
| 1023 | 02-02T23:12 | 23:14 | 1.08882 / 1.08891 / 1.08882 / 1.08891 closed | external_moved 1.08882 @23:14 (MS-13)<br>external_moved 1.08891 @23:14 (MS-13) | hide `M3:ext:20260202T2311:up` @23:14 "M3 ext liq"<br>create `M3:ext:20260202T2314:up` @23:14 "M3 ext liq" |
| 1024 | 02-02T23:15 | 23:17 | 1.08891 / 1.08900 / 1.08891 / 1.08900 closed | external_moved 1.08891 @23:17 (MS-13)<br>external_moved 1.08900 @23:17 (MS-13) | hide `M3:ext:20260202T2314:up` @23:17 "M3 ext liq"<br>create `M3:ext:20260202T2317:up` @23:17 "M3 ext liq" |
| 1027 | 02-02T23:18 | 23:20 | 1.08900 / 1.08900 / 1.08891 / 1.08891 closed | external_moved 1.08900 @23:20 (MS-13) | hide `M3:ext:20260202T2317:up` @23:20 "M3 ext liq"<br>create `M3:ext:20260202T2320:up` @23:20 "M3 ext liq" |
| 1028 | 02-02T23:21 | 23:23 | 1.08891 / 1.08891 / 1.08882 / 1.08882 closed | level_fixed high 1.08900 @23:20 (MS-9, MS-10) | create `M3:level:20260202T2320:high` @23:20 "M3 high" |
| 1171 | 02-03T02:36 | 02:38 | 1.08306 / 1.08306 / 1.08297 / 1.08297 closed | level_erased low 1.08300 (@19:59) cross (MS-7, MS-8)<br>trend_break down (MS-16)<br>pair_closed 1.08300 / 1.08900 (MS-17, MS-18)<br>internal_fixed 1.08900 @23:20 (MS-16)<br>pair_opened 1.08900 (MS-17)<br>external_moved 1.08297 @02:38 (MS-16) | update `M3:level:20260202T1959:low` @02:38 "M3 low crossed"<br>create `M3:break:20260203T0238:down` @02:38 "trend break M3"<br>create `M3:int:20260202T2320:down` @23:20 "M3 int liq"<br>hide `M3:ext:20260202T2320:up` @02:38 "M3 ext liq"<br>create `M3:ext:20260203T0238:down` @02:38 "M3 ext liq" |
| 1174 | 02-03T02:39 | 02:41 | 1.08297 / 1.08297 / 1.08288 / 1.08288 closed | external_moved 1.08297 @02:41 (MS-13)<br>external_moved 1.08288 @02:41 (MS-13) | hide `M3:ext:20260203T0238:down` @02:41 "M3 ext liq"<br>create `M3:ext:20260203T0241:down` @02:41 "M3 ext liq" |
| 1177 | 02-03T02:42 | 02:44 | 1.08288 / 1.08288 / 1.08279 / 1.08279 closed | external_moved 1.08288 @02:44 (MS-13)<br>external_moved 1.08279 @02:44 (MS-13) | hide `M3:ext:20260203T0241:down` @02:44 "M3 ext liq"<br>create `M3:ext:20260203T0244:down` @02:44 "M3 ext liq" |
| 1178 | 02-03T02:45 | 02:47 | 1.08279 / 1.08279 / 1.08270 / 1.08270 closed | external_moved 1.08279 @02:47 (MS-13)<br>external_moved 1.08270 @02:47 (MS-13) | hide `M3:ext:20260203T0244:down` @02:47 "M3 ext liq"<br>create `M3:ext:20260203T0247:down` @02:47 "M3 ext liq" |
| 1181 | 02-03T02:48 | 02:50 | 1.08270 / 1.08270 / 1.08261 / 1.08261 closed | external_moved 1.08270 @02:50 (MS-13)<br>external_moved 1.08261 @02:50 (MS-13) | hide `M3:ext:20260203T0247:down` @02:50 "M3 ext liq"<br>create `M3:ext:20260203T0250:down` @02:50 "M3 ext liq" |
| 1182 | 02-03T02:51 | 02:53 | 1.08261 / 1.08261 / 1.08252 / 1.08252 closed | external_moved 1.08261 @02:53 (MS-13)<br>external_moved 1.08252 @02:53 (MS-13) | hide `M3:ext:20260203T0250:down` @02:53 "M3 ext liq"<br>create `M3:ext:20260203T0253:down` @02:53 "M3 ext liq" |
| 1185 | 02-03T02:54 | 02:56 | 1.08252 / 1.08256 / 1.08250 / 1.08256 closed | external_moved 1.08250 @02:56 (MS-13) | hide `M3:ext:20260203T0253:down` @02:56 "M3 ext liq"<br>create `M3:ext:20260203T0256:down` @02:56 "M3 ext liq" |
| 1188 | 02-03T02:57 | 02:59 | 1.08256 / 1.08265 / 1.08256 / 1.08265 closed | level_fixed low 1.08250 @02:56 (MS-9, MS-10) | create `M3:level:20260203T0256:low` @02:56 "M3 low" |

## Final state

**H1**: trend down; external 1.08250; internal 1.08900; candidate None.

- live highs: 1.08900 @02-02T23:19
- live lows: 1.08250 @02-03T02:54
- erased (kept): high 1.08800 cross, low 1.08500 cross, high 1.08790 cross, low 1.08450 cross, high 1.08730 cross, low 1.08400 cross, high 1.08750 cross, low 1.08380 cross, high 1.08850 cross, low 1.08300 cross
- pairs (kept): 1.08790 / 1.08400 (closed), 1.08750 / 1.08380 (closed), 1.08380 / 1.08850 (closed), 1.08850 / 1.08300 (closed), 1.08300 / 1.08900 (closed), 1.08900 / - (open)
- markers shown: 24

**M5**: trend down; external 1.08250; internal 1.08900; candidate None.

- live highs: 1.08900 @02-02T23:19
- live lows: 1.08250 @02-03T02:59
- erased (kept): high 1.08750 cross, low 1.08380 cross, high 1.08850 cross, low 1.08300 cross
- pairs (kept): 1.08750 / 1.08380 (closed), 1.08380 / 1.08850 (closed), 1.08850 / 1.08300 (closed), 1.08300 / 1.08900 (closed), 1.08900 / - (open)
- markers shown: 17

**M3**: trend down; external 1.08250; internal 1.08900; candidate None.

- live highs: 1.08900 @02-02T23:20
- live lows: 1.08250 @02-03T02:56
- erased (kept): high 1.08750 cross, low 1.08380 cross, high 1.08850 cross, low 1.08300 cross
- pairs (kept): 1.08750 / 1.08380 (closed), 1.08380 / 1.08850 (closed), 1.08850 / 1.08300 (closed), 1.08300 / 1.08900 (closed), 1.08900 / - (open)
- markers shown: 17
