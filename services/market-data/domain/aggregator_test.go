package domain

import (
	"testing"
	"time"
)

var aggregationStart = time.Date(2026, 1, 5, 0, 15, 0, 0, time.UTC)

// minuteCandle builds an M1 candle `minute` minutes after the start of the interval.
func minuteCandle(t *testing.T, minute int, open, high, low, closePoints int64, closed bool) Candle {
	t.Helper()
	instrument, _ := NewInstrument("EURUSD")
	parts := candleParts(t, open, high, low, closePoints)
	parts.Instrument = instrument
	parts.Timeframe = mustTimeframe(t, "M1")
	parts.OpenTime = aggregationStart.Add(time.Duration(minute) * time.Minute)
	parts.Closed = closed
	candle, err := NewCandle(parts)
	if err != nil {
		t.Fatal(err)
	}
	return candle
}

func newAggregator(t *testing.T, code string) *Aggregator {
	t.Helper()
	aggregator, err := NewAggregator(mustTimeframe(t, code))
	if err != nil {
		t.Fatal(err)
	}
	return aggregator
}

func fiveClosedMinutes(t *testing.T) []Candle {
	t.Helper()
	return []Candle{
		minuteCandle(t, 0, 108000, 108050, 107990, 108020, true),
		minuteCandle(t, 1, 108020, 108100, 108010, 108090, true),
		minuteCandle(t, 2, 108090, 108120, 107950, 107980, true),
		minuteCandle(t, 3, 107980, 108010, 107960, 108000, true),
		minuteCandle(t, 4, 108000, 108030, 107990, 108010, true),
	}
}

func TestNewAggregatorRejectsBaseTimeframe(t *testing.T) {
	if _, err := NewAggregator(mustTimeframe(t, "M1")); err == nil {
		t.Error("M1 cannot be aggregated from M1")
	}
}

func TestAggregatorTarget(t *testing.T) {
	if got := newAggregator(t, "M5").Target().String(); got != "M5" {
		t.Errorf("target %s", got)
	}
}

func TestAggregateFullIntervalIsClosed(t *testing.T) {
	aggregator := newAggregator(t, "M5")

	candle, err := aggregator.Aggregate(fiveClosedMinutes(t))

	if err != nil {
		t.Fatal(err)
	}
	if candle.Timeframe().String() != "M5" || !candle.OpenTime().Equal(aggregationStart) || !candle.IsClosed() {
		t.Errorf("identity or state wrong: %s %s closed=%v", candle.Timeframe(), candle.OpenTime(), candle.IsClosed())
	}
	if candle.Open().Points() != 108000 || candle.Close().Points() != 108010 ||
		candle.High().Points() != 108120 || candle.Low().Points() != 107950 {
		t.Errorf("OHLC %s %s %s %s", candle.Open(), candle.High(), candle.Low(), candle.Close())
	}
	if candle.Sequence() != 0 || candle.Source() != SourceSynthetic {
		t.Errorf("sequence %d source %s", candle.Sequence(), candle.Source())
	}
}

func TestAggregatePartialIntervalStaysOpen(t *testing.T) {
	candle, err := newAggregator(t, "M5").Aggregate(fiveClosedMinutes(t)[:3])

	if err != nil {
		t.Fatal(err)
	}
	if candle.IsClosed() || candle.Close().Points() != 107980 || candle.High().Points() != 108120 {
		t.Errorf("closed=%v close=%s high=%s", candle.IsClosed(), candle.Close(), candle.High())
	}
}

func TestAggregateVersionsFollowTheLastM1Candle(t *testing.T) {
	aggregator := newAggregator(t, "M5")
	candles := fiveClosedMinutes(t)
	first := candles[:2]
	first = append(first[:1:1], minuteCandle(t, 1, 108020, 108060, 108010, 108040, false))
	second := []Candle{candles[0], minuteCandle(t, 1, 108020, 108100, 108010, 108090, true)}

	early, errEarly := aggregator.Aggregate(first)
	later, errLater := aggregator.Aggregate(second)

	if errEarly != nil || errLater != nil {
		t.Fatal(errEarly, errLater)
	}
	if early.High().Points() != 108060 || early.Close().Points() != 108040 || early.IsClosed() {
		t.Errorf("early version %s %s", early.High(), early.Close())
	}
	if later.High().Points() != 108100 || later.Close().Points() != 108090 || later.IsClosed() {
		t.Errorf("later version %s %s closed=%v", later.High(), later.Close(), later.IsClosed())
	}
}

func TestAggregateClosesOnlyWithTheLastM1CandleClosed(t *testing.T) {
	candles := fiveClosedMinutes(t)
	candles[4] = minuteCandle(t, 4, 108000, 108030, 107990, 108010, false)
	open, err := newAggregator(t, "M5").Aggregate(candles)
	if err != nil || open.IsClosed() {
		t.Fatalf("last M1 candle still open: err=%v closed=%v", err, open.IsClosed())
	}
	candles[4] = minuteCandle(t, 4, 108000, 108030, 107990, 108010, true)
	closed, err := newAggregator(t, "M5").Aggregate(candles)
	if err != nil || !closed.IsClosed() {
		t.Fatalf("last M1 candle closed: err=%v closed=%v", err, closed.IsClosed())
	}
}

func TestAggregateM15UsesFifteenCandles(t *testing.T) {
	aggregator := newAggregator(t, "M15")
	var candles []Candle
	for minute := 0; minute < 15; minute++ {
		candles = append(candles, minuteCandle(t, minute, 108000, 108000+int64(minute), 108000, 108000, true))
	}

	candle, err := aggregator.Aggregate(candles)

	if err != nil || !candle.IsClosed() || candle.High().Points() != 108014 {
		t.Errorf("err=%v closed=%v high=%s", err, candle.IsClosed(), candle.High())
	}
	if partial, _ := aggregator.Aggregate(candles[:14]); partial.IsClosed() {
		t.Error("14 of 15 candles must stay open")
	}
}

func TestAggregateRejectsInvalidInput(t *testing.T) {
	aggregator := newAggregator(t, "M5")
	good := fiveClosedMinutes(t)
	instrument, _ := NewInstrument("GBPUSD")
	otherParts := candleParts(t, 108000, 108000, 108000, 108000)
	otherParts.Instrument, otherParts.Timeframe, otherParts.OpenTime = instrument, mustTimeframe(t, "M1"), good[1].OpenTime()
	otherInstrument, _ := NewCandle(otherParts)
	notMinute := minuteCandle(t, 0, 108000, 108000, 108000, 108000, true)
	wrongParts := candleParts(t, 108000, 108000, 108000, 108000)
	wrongParts.Instrument, wrongParts.Timeframe, wrongParts.OpenTime = notMinute.Instrument(), mustTimeframe(t, "M5"), aggregationStart.Add(time.Minute)
	wrongTimeframe, _ := NewCandle(wrongParts)
	cases := map[string][]Candle{
		"empty":                  nil,
		"too many":               append(append([]Candle{}, good...), minuteCandle(t, 5, 108000, 108000, 108000, 108000, true)),
		"open before the last":   {minuteCandle(t, 0, 108000, 108000, 108000, 108000, false), good[1]},
		"another instrument":     {good[0], otherInstrument},
		"another base timeframe": {good[0], wrongTimeframe},
		"another interval":       {good[4], minuteCandle(t, 5, 108000, 108000, 108000, 108000, true)},
		"descending":             {good[2], good[1]},
	}
	for name, candles := range cases {
		if _, err := aggregator.Aggregate(candles); err == nil {
			t.Errorf("%s: must be rejected", name)
		}
	}
}
