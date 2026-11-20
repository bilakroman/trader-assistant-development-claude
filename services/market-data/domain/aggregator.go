package domain

import "time"

// Aggregator builds the candle of a longer timeframe from M1 candles (rule 6 of streams.md). It is pure.
type Aggregator struct {
	target Timeframe
}

// NewAggregator creates an aggregator for a timeframe longer than M1.
func NewAggregator(target Timeframe) (*Aggregator, error) {
	if target.IsBase() || target.Duration() <= 0 {
		return nil, NewValidationError("timeframe", "must be longer than M1")
	}
	return &Aggregator{target: target}, nil
}

// Target returns the timeframe this aggregator produces.
func (a *Aggregator) Target() Timeframe {
	return a.target
}

// Aggregate returns the aggregated candle version for the M1 versions of one interval.
// The M1 candles are the latest versions, oldest first, contiguous from the start of the interval;
// all but the last are closed. The result is closed when the interval is complete and its last M1 candle is closed.
func (a *Aggregator) Aggregate(candles []Candle) (Candle, error) {
	if err := a.validate(candles); err != nil {
		return Candle{}, err
	}
	first, last := candles[0], candles[len(candles)-1]
	high, low := first.High(), first.Low()
	for _, candle := range candles[1:] {
		high = maxPrice(high, candle.High())
		low = minPrice(low, candle.Low())
	}
	complete := len(candles) == a.target.CandleCount() && last.IsClosed()
	return NewCandle(CandleParts{
		Instrument: first.Instrument(),
		Timeframe:  a.target,
		OpenTime:   first.OpenTime(),
		Open:       first.Open(),
		High:       high,
		Low:        low,
		Close:      last.Close(),
		Closed:     complete,
		Source:     first.Source(),
	})
}

func (a *Aggregator) validate(candles []Candle) error {
	if len(candles) == 0 {
		return NewValidationError("candles", "at least one M1 candle is required")
	}
	if len(candles) > a.target.CandleCount() {
		return NewValidationError("candles", "more M1 candles than one interval holds")
	}
	start := candles[0].OpenTime()
	if !a.target.Aligned(start) {
		return NewValidationError("candles", "the first M1 candle must open at the start of the interval")
	}
	for position, candle := range candles {
		if !candle.Timeframe().IsBase() || candle.Instrument() != candles[0].Instrument() {
			return NewValidationError("candles", "all candles must be M1 candles of one instrument")
		}
		if !candle.OpenTime().Equal(start.Add(time.Duration(position) * BaseTimeframeDuration)) {
			return NewValidationError("candles", "M1 candles must be contiguous")
		}
		if position < len(candles)-1 && !candle.IsClosed() {
			return NewValidationError("candles", "only the last M1 candle may be open")
		}
	}
	return nil
}

func maxPrice(a, b Price) Price {
	if b.Points() > a.Points() {
		return b
	}
	return a
}

func minPrice(a, b Price) Price {
	if b.Points() < a.Points() {
		return b
	}
	return a
}
