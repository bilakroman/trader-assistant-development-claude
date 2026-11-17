package application

import (
	"fmt"

	"trader-assistant/market-data/domain"
)

type aggregationWindow struct {
	aggregator *domain.Aggregator
	candles    []domain.Candle
}

// CandleAggregation follows the M1 candles of the current interval of each aggregated timeframe and yields
// the aggregated candle version for every M1 version it is given. It holds no sequence numbers.
type CandleAggregation struct {
	windows []*aggregationWindow
}

// NewCandleAggregation creates the aggregation for the given timeframes (each longer than M1).
func NewCandleAggregation(timeframes []domain.Timeframe) (*CandleAggregation, error) {
	aggregation := &CandleAggregation{}
	for _, timeframe := range timeframes {
		aggregator, err := domain.NewAggregator(timeframe)
		if err != nil {
			return nil, fmt.Errorf("aggregation of %s: %w", timeframe, err)
		}
		aggregation.windows = append(aggregation.windows, &aggregationWindow{aggregator: aggregator})
	}
	return aggregation, nil
}

// Add takes the next M1 version and returns the aggregated version of every timeframe, in configured order.
// Versions of the M1 candle already in the window replace it; a candle of a new interval starts a new window.
// M1 candles must arrive in order, without gaps inside an interval.
func (a *CandleAggregation) Add(candle domain.Candle) ([]domain.Candle, error) {
	aggregated := make([]domain.Candle, 0, len(a.windows))
	for _, window := range a.windows {
		result, err := window.add(candle)
		if err != nil {
			return nil, err
		}
		aggregated = append(aggregated, result)
	}
	return aggregated, nil
}

func (w *aggregationWindow) add(candle domain.Candle) (domain.Candle, error) {
	w.place(candle)
	result, err := w.aggregator.Aggregate(w.candles)
	if err != nil {
		return domain.Candle{}, fmt.Errorf("aggregate %s: %w", w.aggregator.Target(), err)
	}
	return result, nil
}

func (w *aggregationWindow) place(candle domain.Candle) {
	target := w.aggregator.Target()
	if len(w.candles) > 0 && !target.AlignDown(w.candles[0].OpenTime()).Equal(target.AlignDown(candle.OpenTime())) {
		w.candles = w.candles[:0]
	}
	if last := len(w.candles) - 1; last >= 0 && w.candles[last].OpenTime().Equal(candle.OpenTime()) {
		w.candles[last] = candle
		return
	}
	w.candles = append(w.candles, candle)
}
