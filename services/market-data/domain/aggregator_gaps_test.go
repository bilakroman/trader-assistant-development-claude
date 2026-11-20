package domain

import (
	"testing"
	"time"
)

// Tests of the stateful Aggregator, named after the rules of streams.md they cover (rules 4, 6, 8 and 9).

var gapDay = time.Date(2025, 3, 7, 10, 0, 0, 0, time.UTC)

// m1At builds a closed M1 candle at hh:mm of gapDay whose prices are derived from the minute, so that each
// candle is recognisable in an aggregate: open = 100000 + minute, close = open + 5, high = open + 10, low = open - 10.
func m1At(t *testing.T, hour, minute int, closed bool) Candle {
	t.Helper()
	return m1WithVolume(t, hour, minute, closed, NoVolume())
}

func m1WithVolume(t *testing.T, hour, minute int, closed bool, volume Volume) Candle {
	t.Helper()
	instrument, _ := NewInstrument("EURUSD")
	base := int64(100000 + (hour-10)*100 + minute)
	candle, err := NewCandle(CandleParts{
		Instrument: instrument, Timeframe: mustTimeframe(t, "M1"),
		OpenTime: gapDay.Add(time.Duration(hour-10)*time.Hour + time.Duration(minute)*time.Minute),
		Open:     mustPrice(t, base), High: mustPrice(t, base+10), Low: mustPrice(t, base-10), Close: mustPrice(t, base+5),
		Closed: closed, Source: SourceHistdata, Volume: volume,
	})
	if err != nil {
		t.Fatal(err)
	}
	return candle
}

func feedAll(t *testing.T, aggregator *Aggregator, candles ...Candle) [][]Candle {
	t.Helper()
	var results [][]Candle
	for _, candle := range candles {
		yielded, err := aggregator.Feed(candle)
		if err != nil {
			t.Fatal(err)
		}
		results = append(results, yielded)
	}
	return results
}

func requireOpenTimes(t *testing.T, candles []Candle, want ...string) {
	t.Helper()
	if len(candles) != len(want) {
		t.Fatalf("got %d candles, want %d", len(candles), len(want))
	}
	for position, candle := range candles {
		if got := candle.OpenTime().Format("15:04"); got != want[position] {
			t.Errorf("candle %d opens at %s, want %s", position, got, want[position])
		}
	}
}

func TestRule6GapAtTheStartTheOpenIsTheOpenOfTheFirstExistingM1Candle(t *testing.T) {
	aggregator := newAggregator(t, "M5")

	yielded := feedAll(t, aggregator, m1At(t, 10, 1, true), m1At(t, 10, 2, true))

	version := yielded[1][0]
	if version.OpenTime().Format("15:04") != "10:00" {
		t.Errorf("the interval opens at 10:00, got %s", version.OpenTime())
	}
	if version.Open().Points() != 100001 {
		t.Errorf("open %d is not the open of the 10:01 candle", version.Open().Points())
	}
}

func TestRule6GapInTheMiddleIsAbsentFromTheExtremes(t *testing.T) {
	aggregator := newAggregator(t, "M5")
	lowest := m1At(t, 10, 0, true)
	skipped := m1At(t, 10, 2, true) // 10:01 is missing; 10:02 is the only candle with the highest high
	closing := m1At(t, 10, 4, true)

	yielded := feedAll(t, aggregator, lowest, skipped, closing)

	version := yielded[2][0]
	if version.High().Points() != 100014 || version.Low().Points() != 99990 || version.Close().Points() != 100009 {
		t.Errorf("high %d low %d close %d", version.High().Points(), version.Low().Points(), version.Close().Points())
	}
	if !version.IsClosed() {
		t.Error("the last slot closed, so the candle is closed even though 10:01 and 10:03 are missing")
	}
}

func TestRule6GapAtTheEndClosesWhenAnM1CandleOfALaterIntervalArrives(t *testing.T) {
	aggregator := newAggregator(t, "M5")
	feedAll(t, aggregator, m1At(t, 10, 0, true), m1At(t, 10, 1, true), m1At(t, 10, 2, true))

	yielded, err := aggregator.Feed(m1At(t, 10, 5, true))

	if err != nil {
		t.Fatal(err)
	}
	requireOpenTimes(t, yielded, "10:00", "10:05")
	if !yielded[0].IsClosed() || yielded[0].Close().Points() != 100007 {
		t.Errorf("the previous interval closes with its latest data: closed=%v close=%d", yielded[0].IsClosed(), yielded[0].Close().Points())
	}
	if yielded[1].IsClosed() {
		t.Error("the new interval has only its first candle, which is not the last slot")
	}
}

func TestRule6TheLastSlotClosesTheCandleAtOnceAndNothingIsOwedLater(t *testing.T) {
	aggregator := newAggregator(t, "M5")
	results := feedAll(t, aggregator, m1At(t, 10, 3, true), m1At(t, 10, 4, true))
	if !results[1][0].IsClosed() {
		t.Fatal("the candle of the last slot closes the interval")
	}

	yielded, err := aggregator.Feed(m1At(t, 10, 5, true))

	if err != nil {
		t.Fatal(err)
	}
	requireOpenTimes(t, yielded, "10:05")
}

func TestRule6AnIntervalWithoutM1CandlesYieldsNoAggregate(t *testing.T) {
	aggregator := newAggregator(t, "M5")
	feedAll(t, aggregator, m1At(t, 10, 0, true))

	yielded, err := aggregator.Feed(m1At(t, 10, 10, true))

	if err != nil {
		t.Fatal(err)
	}
	requireOpenTimes(t, yielded, "10:00", "10:10")
}

func TestRule6AWholeMissingHourYieldsNoH1Candle(t *testing.T) {
	aggregator := newAggregator(t, "H1")
	feedAll(t, aggregator, m1At(t, 10, 58, true), m1At(t, 10, 59, true))

	yielded, err := aggregator.Feed(m1At(t, 12, 0, true))

	if err != nil {
		t.Fatal(err)
	}
	requireOpenTimes(t, yielded, "12:00")
}

func TestRule6H1IsAlignedToTheFullHourAndClosedByItsLastSlot(t *testing.T) {
	aggregator := newAggregator(t, "H1")

	results := feedAll(t, aggregator, m1At(t, 10, 37, true), m1At(t, 10, 59, true))

	if results[0][0].OpenTime().Format("15:04") != "10:00" || results[0][0].IsClosed() {
		t.Errorf("H1 opens at 10:00 and is still open: %s closed=%v", results[0][0].OpenTime(), results[0][0].IsClosed())
	}
	if !results[1][0].IsClosed() {
		t.Error("the 10:59 candle closes the hour")
	}
}

func TestRule6EveryNewVersionOfAnM1CandleIsANewVersionOfTheAggregate(t *testing.T) {
	aggregator := newAggregator(t, "M5")

	results := feedAll(t, aggregator, m1At(t, 10, 0, true), m1At(t, 10, 1, false), m1At(t, 10, 1, true))

	if len(results[1]) != 1 || len(results[2]) != 1 {
		t.Fatalf("one aggregate version per M1 version, got %d and %d", len(results[1]), len(results[2]))
	}
	if results[1][0].IsClosed() || results[2][0].IsClosed() {
		t.Error("the interval is not complete")
	}
	if results[1][0].Close().Points() != results[2][0].Close().Points() {
		t.Error("the closed M1 version carries the same prices here, so the aggregate close is the same")
	}
}

func TestRule6AggregateInheritsTheSourceOfItsM1Candles(t *testing.T) {
	yielded := feedAll(t, newAggregator(t, "M5"), m1At(t, 10, 0, true))

	if yielded[0][0].Source() != SourceHistdata {
		t.Errorf("source %s", yielded[0][0].Source())
	}
}

func TestRule6VolumeIsTheSumWhenEveryM1CandleHasOne(t *testing.T) {
	ten, _ := ParseVolume("10")
	fiveHalf, _ := ParseVolume("5.5")

	results := feedAll(t, newAggregator(t, "M5"), m1WithVolume(t, 10, 0, true, ten), m1WithVolume(t, 10, 1, true, fiveHalf))

	if got := results[1][0].Volume().String(); got != "15.5" {
		t.Errorf("volume %q", got)
	}
}

func TestRule6VolumeIsAbsentWhenOneM1CandleHasNone(t *testing.T) {
	ten, _ := ParseVolume("10")

	results := feedAll(t, newAggregator(t, "M5"), m1WithVolume(t, 10, 0, true, ten), m1At(t, 10, 1, true))

	if results[1][0].Volume().IsPresent() {
		t.Error("an aggregate carries a volume only if all its M1 candles do")
	}
}

func TestRule9FlushClosesTheIntervalInProgressWithItsLatestData(t *testing.T) {
	aggregator := newAggregator(t, "M15")
	feedAll(t, aggregator, m1At(t, 10, 0, true), m1At(t, 10, 7, true))

	flushed, err := aggregator.Flush()

	if err != nil {
		t.Fatal(err)
	}
	requireOpenTimes(t, flushed, "10:00")
	if !flushed[0].IsClosed() || flushed[0].Close().Points() != 100012 || flushed[0].High().Points() != 100017 {
		t.Errorf("closed=%v close=%d high=%d", flushed[0].IsClosed(), flushed[0].Close().Points(), flushed[0].High().Points())
	}
}

func TestRule9FlushOwesNothingWhenTheLastSlotAlreadyClosedTheCandle(t *testing.T) {
	aggregator := newAggregator(t, "M5")
	feedAll(t, aggregator, m1At(t, 10, 4, true))

	flushed, err := aggregator.Flush()

	if err != nil || len(flushed) != 0 {
		t.Errorf("flush after a closed candle: %v %d", err, len(flushed))
	}
}

func TestRule9FlushTwiceYieldsTheClosingOnlyOnce(t *testing.T) {
	aggregator := newAggregator(t, "M5")
	feedAll(t, aggregator, m1At(t, 10, 1, true))

	first, _ := aggregator.Flush()
	second, err := aggregator.Flush()

	if len(first) != 1 || err != nil || len(second) != 0 {
		t.Errorf("first %d, second %d, err %v", len(first), len(second), err)
	}
}

func TestRule9FlushOfAnAggregatorThatSawNothingYieldsNothing(t *testing.T) {
	flushed, err := newAggregator(t, "H1").Flush()

	if err != nil || len(flushed) != 0 {
		t.Errorf("%v %d", err, len(flushed))
	}
}

func TestRule4AnM1CandleOfAnEarlierTimeIsRejected(t *testing.T) {
	aggregator := newAggregator(t, "M5")
	feedAll(t, aggregator, m1At(t, 10, 3, true))

	if _, err := aggregator.Feed(m1At(t, 10, 2, true)); err == nil {
		t.Error("the stream never goes back")
	}
}

func TestFeedRejectsCandlesThatAreNotM1OfOneInstrument(t *testing.T) {
	aggregator := newAggregator(t, "M5")
	other, _ := NewInstrument("GBPUSD")
	parts := candleParts(t, 100000, 100010, 99990, 100005)
	parts.Instrument, parts.OpenTime = other, gapDay.Add(time.Minute)
	foreign, _ := NewCandle(parts)
	parts.Timeframe = mustTimeframe(t, "M5")
	notM1, _ := NewCandle(parts)
	feedAll(t, aggregator, m1At(t, 10, 0, true))

	if _, err := aggregator.Feed(foreign); err == nil {
		t.Error("another instrument must be rejected")
	}
	if _, err := newAggregator(t, "M5").Feed(notM1); err == nil {
		t.Error("an M5 candle is not an M1 candle")
	}
}
