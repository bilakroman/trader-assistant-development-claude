package domain

import "testing"

// Tests of M3 aggregation (iteration 4): the gap, closing and end-of-data rules of streams.md rules 6 and 9 hold for
// M3 as for M5, M15 and H1. Prices follow m1At: open = 100000 + minute, close = open + 5, high = open + 10,
// low = open - 10.

func TestM3FirstMinuteMissingOpensAtTheIntervalStartWithTheOpenOfTheSecondMinute(t *testing.T) {
	aggregator := newAggregator(t, "M3")

	results := feedAll(t, aggregator, m1At(t, 10, 4, true), m1At(t, 10, 5, true))

	version := results[1][0]
	if version.OpenTime().Format("15:04") != "10:03" || version.Open().Points() != 100004 {
		t.Errorf("opens at %s with %d, want 10:03 with 100004", version.OpenTime().Format("15:04"), version.Open().Points())
	}
	if !version.IsClosed() || version.Close().Points() != 100010 || version.Low().Points() != 99994 {
		t.Errorf("closed=%v close=%d low=%d", version.IsClosed(), version.Close().Points(), version.Low().Points())
	}
}

func TestM3MiddleMinuteMissingIsAbsentAndTheLastSlotClosesTheCandle(t *testing.T) {
	aggregator := newAggregator(t, "M3")

	results := feedAll(t, aggregator, m1At(t, 10, 6, true), m1At(t, 10, 8, true))

	version := results[1][0]
	if version.OpenTime().Format("15:04") != "10:06" || !version.IsClosed() {
		t.Errorf("opens at %s closed=%v", version.OpenTime().Format("15:04"), version.IsClosed())
	}
	if version.Open().Points() != 100006 || version.High().Points() != 100018 || version.Low().Points() != 99996 ||
		version.Close().Points() != 100013 {
		t.Errorf("open %d high %d low %d close %d", version.Open().Points(), version.High().Points(), version.Low().Points(),
			version.Close().Points())
	}
}

func TestM3LastMinuteMissingClosesWhenAnM1CandleOfALaterIntervalArrives(t *testing.T) {
	aggregator := newAggregator(t, "M3")
	first := feedAll(t, aggregator, m1At(t, 10, 0, true), m1At(t, 10, 1, true))
	if first[1][0].IsClosed() {
		t.Fatal("10:02 is missing, the candle stays open until a later interval is known")
	}

	yielded, err := aggregator.Feed(m1At(t, 10, 3, false))

	if err != nil {
		t.Fatal(err)
	}
	requireOpenTimes(t, yielded, "10:00", "10:03")
	if !yielded[0].IsClosed() || yielded[0].Close().Points() != 100006 {
		t.Errorf("closing of 10:00: closed=%v close=%d", yielded[0].IsClosed(), yielded[0].Close().Points())
	}
	if yielded[1].IsClosed() {
		t.Error("10:03 has only its first, open candle")
	}
}

func TestM3WholeIntervalMissingYieldsNoM3Candle(t *testing.T) {
	aggregator := newAggregator(t, "M3")
	feedAll(t, aggregator, m1At(t, 10, 0, true))

	yielded, err := aggregator.Feed(m1At(t, 10, 6, true))

	if err != nil {
		t.Fatal(err)
	}
	requireOpenTimes(t, yielded, "10:00", "10:06")
}

func TestM3EndOfDataFlushClosesTheIntervalInProgress(t *testing.T) {
	aggregator := newAggregator(t, "M3")
	feedAll(t, aggregator, m1At(t, 10, 57, true), m1At(t, 10, 58, true))

	flushed, err := aggregator.Flush()

	if err != nil {
		t.Fatal(err)
	}
	requireOpenTimes(t, flushed, "10:57")
	if !flushed[0].IsClosed() || flushed[0].Close().Points() != 100063 || flushed[0].High().Points() != 100068 {
		t.Errorf("closed=%v close=%d high=%d", flushed[0].IsClosed(), flushed[0].Close().Points(), flushed[0].High().Points())
	}
}

func TestM3EndOfDataAfterTheLastSlotOwesNothing(t *testing.T) {
	aggregator := newAggregator(t, "M3")
	feedAll(t, aggregator, m1At(t, 10, 59, true))

	flushed, err := aggregator.Flush()

	if err != nil || len(flushed) != 0 {
		t.Errorf("flush after the closed 10:57 candle: %v %d", err, len(flushed))
	}
}

func TestM3NeverCrossesTheFullHour(t *testing.T) {
	aggregator := newAggregator(t, "M3")
	feedAll(t, aggregator, m1At(t, 10, 59, true))

	yielded, err := aggregator.Feed(m1At(t, 11, 0, true))

	if err != nil {
		t.Fatal(err)
	}
	requireOpenTimes(t, yielded, "11:00")
}
