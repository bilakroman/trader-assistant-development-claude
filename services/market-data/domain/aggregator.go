package domain

// Aggregator builds the candles of one longer timeframe from M1 candles (rule 6 of streams.md).
//
// It follows the M1 versions of the interval in progress. M1 candles missing from a gap are simply absent from the
// aggregate; an interval without any M1 candle yields nothing. An aggregate is closed when its last M1 slot closes,
// or, if that slot has no candle, when an M1 candle of a later interval is fed in, or on Flush.
type Aggregator struct {
	target Timeframe
	window []Candle
	// awaitingClose is true while the candle of the window was last yielded open: its closing version is still owed.
	awaitingClose bool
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

// Feed takes the next M1 version and returns the aggregated versions it causes, oldest first: first the closing
// version of the previous interval when this candle opens a later interval and that one is still owed, then the
// version of the candle's own interval. A version of the M1 candle already in the window replaces it.
func (a *Aggregator) Feed(candle Candle) ([]Candle, error) {
	if err := a.checkFeedable(candle); err != nil {
		return nil, err
	}
	var yielded []Candle
	if len(a.window) > 0 && !a.inWindowInterval(candle) {
		closing, err := a.closePending()
		if err != nil {
			return nil, err
		}
		yielded = append(yielded, closing...)
		a.window = a.window[:0]
	}
	a.place(candle)
	version, err := a.Aggregate(a.window)
	if err != nil {
		return nil, err
	}
	a.awaitingClose = !version.IsClosed()
	return append(yielded, version), nil
}

// Flush closes the interval in progress at the end of the data. It yields nothing when no closing version is owed.
func (a *Aggregator) Flush() ([]Candle, error) {
	closing, err := a.closePending()
	if err != nil {
		return nil, err
	}
	a.window = a.window[:0]
	return closing, nil
}

// Aggregate returns the aggregated version for the latest M1 versions of one interval, oldest first, in strictly
// ascending order. Slots may be missing. All but the last M1 candle are closed. The result is closed when the
// interval's last M1 slot is present and closed.
func (a *Aggregator) Aggregate(candles []Candle) (Candle, error) {
	if err := a.validate(candles); err != nil {
		return Candle{}, err
	}
	last := candles[len(candles)-1]
	lastSlot := a.target.AlignDown(last.OpenTime()).Add(a.target.Duration() - BaseTimeframeDuration)
	return a.build(candles, last.IsClosed() && last.OpenTime().Equal(lastSlot))
}

func (a *Aggregator) closePending() ([]Candle, error) {
	if !a.awaitingClose {
		return nil, nil
	}
	closing, err := a.build(a.window, true)
	if err != nil {
		return nil, err
	}
	a.awaitingClose = false
	return []Candle{closing}, nil
}

func (a *Aggregator) build(candles []Candle, closed bool) (Candle, error) {
	first, last := candles[0], candles[len(candles)-1]
	high, low, volume := first.High(), first.Low(), first.Volume()
	for _, candle := range candles[1:] {
		high = maxPrice(high, candle.High())
		low = minPrice(low, candle.Low())
		volume = volume.Plus(candle.Volume())
	}
	return NewCandle(CandleParts{
		Instrument: first.Instrument(),
		Timeframe:  a.target,
		OpenTime:   a.target.AlignDown(first.OpenTime()),
		Open:       first.Open(),
		High:       high,
		Low:        low,
		Close:      last.Close(),
		Closed:     closed,
		Source:     first.Source(),
		Volume:     volume,
	})
}

func (a *Aggregator) validate(candles []Candle) error {
	if len(candles) == 0 {
		return NewValidationError("candles", "at least one M1 candle is required")
	}
	if len(candles) > a.target.CandleCount() {
		return NewValidationError("candles", "more M1 candles than one interval holds")
	}
	interval := a.target.AlignDown(candles[0].OpenTime())
	for position, candle := range candles {
		if !candle.Timeframe().IsBase() || candle.Instrument() != candles[0].Instrument() {
			return NewValidationError("candles", "all candles must be M1 candles of one instrument")
		}
		if !a.target.AlignDown(candle.OpenTime()).Equal(interval) {
			return NewValidationError("candles", "all M1 candles must belong to one interval")
		}
		if position > 0 && !candle.OpenTime().After(candles[position-1].OpenTime()) {
			return NewValidationError("candles", "M1 candles must be in ascending order")
		}
		if position < len(candles)-1 && !candle.IsClosed() {
			return NewValidationError("candles", "only the last M1 candle may be open")
		}
	}
	return nil
}

func (a *Aggregator) checkFeedable(candle Candle) error {
	if !candle.Timeframe().IsBase() {
		return NewValidationError("candle", "only M1 candles can be aggregated")
	}
	if len(a.window) == 0 {
		return nil
	}
	latest := a.window[len(a.window)-1]
	if candle.Instrument() != latest.Instrument() {
		return NewValidationError("candle", "all candles must be of one instrument")
	}
	if candle.OpenTime().Before(latest.OpenTime()) {
		return NewValidationError("candle", "M1 candles must arrive in order")
	}
	return nil
}

func (a *Aggregator) inWindowInterval(candle Candle) bool {
	return a.target.AlignDown(candle.OpenTime()).Equal(a.target.AlignDown(a.window[0].OpenTime()))
}

func (a *Aggregator) place(candle Candle) {
	if last := len(a.window) - 1; last >= 0 && a.window[last].OpenTime().Equal(candle.OpenTime()) {
		a.window[last] = candle
		return
	}
	a.window = append(a.window, candle)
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
