package application

import "trader-assistant/market-data/domain"

// CandleHistory answers history requests from the store only.
type CandleHistory struct {
	store CandleStore
}

// NewCandleHistory creates the history use case.
func NewCandleHistory(store CandleStore) *CandleHistory {
	return &CandleHistory{store: store}
}

// Find returns the candles matching the query.
func (h *CandleHistory) Find(query CandleQuery) []domain.Candle {
	return h.store.Query(query)
}
