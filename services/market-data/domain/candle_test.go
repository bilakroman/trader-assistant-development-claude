package domain

import (
	"errors"
	"testing"
	"time"
)

func mustPrice(t *testing.T, points int64) Price {
	t.Helper()
	price, err := NewPrice(points)
	if err != nil {
		t.Fatal(err)
	}
	return price
}

func candleParts(t *testing.T, open, high, low, closePoints int64) CandleParts {
	t.Helper()
	instrument, _ := NewInstrument("EURUSD")
	timeframe, _ := NewTimeframe("M1")
	return CandleParts{
		Instrument: instrument, Timeframe: timeframe,
		OpenTime: time.Date(2026, 1, 5, 0, 0, 0, 0, time.FixedZone("x", 3600)),
		Open:     mustPrice(t, open), High: mustPrice(t, high), Low: mustPrice(t, low), Close: mustPrice(t, closePoints),
		Closed: true, Source: SourceSynthetic,
	}
}

func TestNewCandleAcceptsValidInvariants(t *testing.T) {
	candle, err := NewCandle(candleParts(t, 108000, 108050, 107990, 108020))
	if err != nil {
		t.Fatal(err)
	}
	if candle.Open().Points() != 108000 || candle.High().Points() != 108050 || candle.Low().Points() != 107990 ||
		candle.Close().Points() != 108020 || !candle.IsClosed() || candle.Source() != SourceSynthetic ||
		candle.Instrument().String() != "EURUSD" || candle.Timeframe().String() != "M1" || candle.Sequence() != 0 {
		t.Errorf("unexpected candle %+v", candle)
	}
	if candle.OpenTime().Location() != time.UTC {
		t.Error("open time must be UTC")
	}
}

func TestNewCandleRejectsBrokenInvariants(t *testing.T) {
	cases := map[string]CandleParts{
		"high below close": candleParts(t, 108000, 108010, 107990, 108020),
		"high below open":  candleParts(t, 108030, 108020, 107990, 108010),
		"low above open":   candleParts(t, 108000, 108050, 108005, 108020),
		"low above close":  candleParts(t, 108030, 108050, 108025, 108020),
	}
	for name, parts := range cases {
		_, err := NewCandle(parts)
		var validation *ValidationError
		if !errors.As(err, &validation) {
			t.Errorf("%s: want ValidationError, got %v", name, err)
		}
	}
}

func TestNewCandleRequiresSource(t *testing.T) {
	parts := candleParts(t, 108000, 108050, 107990, 108020)
	parts.Source = ""
	if _, err := NewCandle(parts); err == nil {
		t.Error("empty source must be rejected")
	}
}

func TestWithSequence(t *testing.T) {
	candle, _ := NewCandle(candleParts(t, 108000, 108050, 107990, 108020))
	versioned, err := candle.WithSequence(7)
	if err != nil || versioned.Sequence() != 7 || candle.Sequence() != 0 {
		t.Errorf("WithSequence must return a copy: %v %d %d", err, versioned.Sequence(), candle.Sequence())
	}
	if _, err := candle.WithSequence(0); err == nil {
		t.Error("sequence 0 must be rejected")
	}
}

func TestValidationErrorMessage(t *testing.T) {
	if got := NewValidationError("high", "too low").Error(); got != "invalid high: too low" {
		t.Errorf("got %q", got)
	}
}
