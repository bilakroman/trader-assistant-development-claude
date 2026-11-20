package domain

import "time"

// Source tells where market data comes from. Synthetic data is never presented as real.
type Source string

const (
	// SourceSynthetic marks data produced by the deterministic generator.
	SourceSynthetic Source = "synthetic"
	// SourceHistdata marks minute candles imported from the owner's CSV files.
	SourceHistdata Source = "histdata"
)

// CandleParts are the raw ingredients of a Candle.
type CandleParts struct {
	Instrument Instrument
	Timeframe  Timeframe
	OpenTime   time.Time
	Open       Price
	High       Price
	Low        Price
	Close      Price
	Closed     bool
	Source     Source
	Sequence   uint64
	Volume     Volume
}

// Candle is one version of an OHLC candle. It is immutable; identity is
// (instrument, timeframe, open time) and the highest sequence wins.
type Candle struct {
	parts CandleParts
}

// NewCandle validates the invariants: high >= max(open, close) and low <= min(open, close).
func NewCandle(parts CandleParts) (Candle, error) {
	if parts.Instrument.String() == "" || parts.Timeframe.String() == "" {
		return Candle{}, NewValidationError("candle", "instrument and timeframe are required")
	}
	if parts.High.Points() < max(parts.Open.Points(), parts.Close.Points()) {
		return Candle{}, NewValidationError("high", "must be at least max(open, close)")
	}
	if parts.Low.Points() > min(parts.Open.Points(), parts.Close.Points()) {
		return Candle{}, NewValidationError("low", "must be at most min(open, close)")
	}
	if parts.Source == "" {
		return Candle{}, NewValidationError("source", "is required")
	}
	parts.OpenTime = parts.OpenTime.UTC()
	return Candle{parts: parts}, nil
}

// WithSequence returns a copy carrying the given version number (>= 1).
func (c Candle) WithSequence(sequence uint64) (Candle, error) {
	if sequence == 0 {
		return Candle{}, NewValidationError("sequence", "must be at least 1")
	}
	c.parts.Sequence = sequence
	return c, nil
}

// Instrument returns the instrument.
func (c Candle) Instrument() Instrument { return c.parts.Instrument }

// Timeframe returns the timeframe.
func (c Candle) Timeframe() Timeframe { return c.parts.Timeframe }

// OpenTime returns the start of the candle interval in UTC.
func (c Candle) OpenTime() time.Time { return c.parts.OpenTime }

// Open returns the opening price.
func (c Candle) Open() Price { return c.parts.Open }

// High returns the highest price.
func (c Candle) High() Price { return c.parts.High }

// Low returns the lowest price.
func (c Candle) Low() Price { return c.parts.Low }

// Close returns the closing price (the latest price while the candle is open).
func (c Candle) Close() Price { return c.parts.Close }

// IsClosed tells whether this is the final version of the candle.
func (c Candle) IsClosed() bool { return c.parts.Closed }

// Source returns the origin of the data.
func (c Candle) Source() Source { return c.parts.Source }

// Volume returns the traded volume; absent when the source has none.
func (c Candle) Volume() Volume { return c.parts.Volume }

// Sequence returns the version number, 0 while none is assigned.
func (c Candle) Sequence() uint64 { return c.parts.Sequence }
