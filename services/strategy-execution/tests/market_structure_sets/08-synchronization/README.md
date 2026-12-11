# Set 08-synchronization: one moment across H1, M5 and M3 (AC-I7-11)

Same stream form, price path and rules as set 7 (read its README first); the fall starts at 10:23. MS-31: the markups of all
timeframes reflect one moment of the market; while a gap is not recovered no state past that moment is given out.

`synchronized_moment` in `expected.json` is the newest M1 minute up to which every timeframe is resolved: the minute before the
oldest unresolved expected version of any timeframe, the minute before a lost range that waits for the history, and never
later than the newest M1 minute. The events (drafts) of the module are given out only up to this moment; per step `taken`
shows the minute of the newest version taken by each timeframe.

## Scenarios

| id | minute | damage | required |
| --- | --- | --- | --- |
| G1 | 10:10 | the M5 version after the open M1 version is lost | until the deadline (20 s) H1 and M3 are at 10:10 and M5 at 10:09; the sync moment stays 10:09 (steps 84-86: M5 restored at step 84, the closed version still to come); it becomes 10:10 at step 87, when every timeframe has taken the closed version of 10:10 |
| G2 | 10:15-10:16 | M1 versions 10:15 (open, closed) and 10:16 (open) lost with their aggregates; the history answer comes 12 s after the next M1 version | the sync moment stays 10:14 while the range waits (steps 120-123); the answer restores 10:15, the waiting rows are processed, the moment goes on (step 124) |

Rows that differ from the normal flow:

| step | at | row | the run does | skipped / waits | requests | sync moment | rule |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 84 | 10:11:00.0 | M1 10:10 C 10110 | M5 10:10 @10:10 H 10105 (restored) | - | - | 10:09 | MS-32, MS-33 |
| 120 | 10:17:00.0 | M1 10:16 C 10170 | - | - | M1 10:15-10:16, candle did not arrive, complete | 10:14 | MS-32, MS-34 |
| 121 | 10:17:00.1 | M3 10:15 C 10170 | - | waits for the history answer | - | 10:14 | MS-31 |
| 122 | 10:17:00.2 | M5 10:15 C 10170 | - | waits for the history answer | - | 10:14 | MS-31 |
| 123 | 10:17:00.3 | H1 10:00 C 10170 | - | waits for the history answer | - | 10:14 | MS-31 |
| 124 | 10:17:12.0 | M1 10:15 C 10160 (M1 2026-01-12T10:15 .. 10:16) | M3 10:15 @10:15 H 10160 (restored)<br>M5 10:15 @10:15 H 10160 (restored)<br>H1 10:00 @10:15 H 10160 (restored)<br>M3 10:15 @10:16 H 10170 (real)<br>M5 10:15 @10:16 H 10170 (real)<br>H1 10:00 @10:16 H 10170 (real) | - | - | 10:16 | MS-32, MS-33 |

Sync moment through the normal minutes: each minute the moment is the previous minute until the last aggregate of the current
M1 version is taken (the M1 version is first, then M3, M5, H1), and the current minute after it; see `synchronized_moment` of every step.
The only markup changes are the first highs of M3 and M5 in the fall.
