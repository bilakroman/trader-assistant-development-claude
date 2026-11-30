package application

import (
	"fmt"

	"trader-assistant/market-data/domain"
)

// CandleAggregation runs one Aggregator per served timeframe and yields the aggregated versions of each M1 version
// in the order of rule 6 of streams.md: every version of M3, then of M5, then of M15, then of H1 (finest first, as
// ServedStreams orders them). It holds no sequence numbers.
type CandleAggregation struct {
	aggregators []*domain.Aggregator
}

// NewCandleAggregation creates the aggregation for the given timeframes (each longer than M1), finest first.
func NewCandleAggregation(timeframes []domain.Timeframe) (*CandleAggregation, error) {
	aggregation := &CandleAggregation{}
	for _, timeframe := range timeframes {
		aggregator, err := domain.NewAggregator(timeframe)
		if err != nil {
			return nil, fmt.Errorf("aggregation of %s: %w", timeframe, err)
		}
		aggregation.aggregators = append(aggregation.aggregators, aggregator)
	}
	return aggregation, nil
}

// Add takes the next M1 version and returns the aggregated versions it causes, timeframe by timeframe. A timeframe
// whose interval the candle leaves yields the closing version of that interval before the version of the new one.
// M1 candles must arrive in order; slots may be missing.
func (a *CandleAggregation) Add(candle domain.Candle) ([]domain.Candle, error) {
	var versions []domain.Candle
	for _, aggregator := range a.aggregators {
		yielded, err := aggregator.Feed(candle)
		if err != nil {
			return nil, fmt.Errorf("aggregate %s: %w", aggregator.Target(), err)
		}
		versions = append(versions, yielded...)
	}
	return versions, nil
}

// Flush closes the intervals in progress at the end of the data, in the same timeframe order.
func (a *CandleAggregation) Flush() ([]domain.Candle, error) {
	var versions []domain.Candle
	for _, aggregator := range a.aggregators {
		closing, err := aggregator.Flush()
		if err != nil {
			return nil, fmt.Errorf("flush %s: %w", aggregator.Target(), err)
		}
		versions = append(versions, closing...)
	}
	return versions, nil
}
