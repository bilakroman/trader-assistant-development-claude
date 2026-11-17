package application

import (
	"context"
	"errors"
	"fmt"

	"trader-assistant/market-data/domain"
)

// ErrStreamNotServed means the instrument or timeframe of a query is valid but not served by this instance.
var ErrStreamNotServed = errors.New("stream is not served")

// CandleHistory answers history requests from the store only.
type CandleHistory struct {
	store  CandleStore
	served domain.ServedStreams
}

// NewCandleHistory creates the history use case.
func NewCandleHistory(store CandleStore, served domain.ServedStreams) *CandleHistory {
	return &CandleHistory{store: store, served: served}
}

// Find returns the candles matching the query, or ErrStreamNotServed.
func (h *CandleHistory) Find(ctx context.Context, query CandleQuery) ([]domain.Candle, error) {
	if !h.served.Serves(query.Key()) {
		return nil, fmt.Errorf("%s: %w", query.Key(), ErrStreamNotServed)
	}
	candles, err := h.store.Query(ctx, query)
	if err != nil {
		return nil, fmt.Errorf("query candles: %w", err)
	}
	return candles, nil
}
