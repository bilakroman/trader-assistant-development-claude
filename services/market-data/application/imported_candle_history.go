package application

import (
	"context"
	"errors"
	"fmt"

	"trader-assistant/market-data/domain"
)

const (
	importedPageSize = 1000
	// importedSequence is the version number of imported candles: they are final and have no stream history.
	importedSequence = 1
)

// ErrImportedDataUnavailable means the instance is not in replay mode, so there is no imported data to read.
var ErrImportedDataUnavailable = errors.New("imported candles are not available in generator mode")

// ImportedCandleHistory answers requests for the full imported period regardless of the replay cursor. M1 comes
// from the imported rows; M3, M5, M15 and H1 are aggregated from them on the fly by the same Aggregator the stream uses.
// Only closed candles are returned: the end of the range is the end of the data for every interval still pending.
type ImportedCandleHistory struct {
	imported ImportedCandles
	mode     domain.MarketMode
}

// NewImportedCandleHistory creates the use case.
func NewImportedCandleHistory(imported ImportedCandles, mode domain.MarketMode) *ImportedCandleHistory {
	return &ImportedCandleHistory{imported: imported, mode: mode}
}

// Find returns the oldest candles of the range, at most the limit of the query.
func (h *ImportedCandleHistory) Find(ctx context.Context, query ImportedCandleQuery) ([]domain.Candle, error) {
	if !h.mode.IsReplay() {
		return nil, ErrImportedDataUnavailable
	}
	_, _, found, err := h.imported.Bounds(ctx, query.Instrument())
	if err != nil {
		return nil, fmt.Errorf("read the bounds of the imported data: %w", err)
	}
	if !found {
		return nil, fmt.Errorf("%s: %w", query.Instrument(), ErrNoImportedData)
	}
	if query.Timeframe().IsBase() {
		return h.minutes(ctx, query)
	}
	return h.aggregated(ctx, query)
}

func (h *ImportedCandleHistory) minutes(ctx context.Context, query ImportedCandleQuery) ([]domain.Candle, error) {
	candles, err := h.imported.Between(ctx, query.Instrument(), query.From(), query.To(), query.Limit())
	if err != nil {
		return nil, fmt.Errorf("read imported candles: %w", err)
	}
	return h.sequenced(candles)
}

func (h *ImportedCandleHistory) aggregated(ctx context.Context, query ImportedCandleQuery) ([]domain.Candle, error) {
	aggregator, err := domain.NewAggregator(query.Timeframe())
	if err != nil {
		return nil, err
	}
	closed := make([]domain.Candle, 0, min(query.Limit(), importedPageSize))
	end := query.Timeframe().AlignUp(query.To())
	for from := query.Timeframe().AlignUp(query.From()); from.Before(end) && len(closed) < query.Limit(); {
		page, err := h.imported.Between(ctx, query.Instrument(), from, end, importedPageSize)
		if err != nil {
			return nil, fmt.Errorf("read imported candles: %w", err)
		}
		if closed, err = h.feed(aggregator, page, closed, query.Limit()); err != nil {
			return nil, err
		}
		if len(page) < importedPageSize {
			break
		}
		from = page[len(page)-1].OpenTime().Add(domain.BaseTimeframeDuration)
	}
	if len(closed) < query.Limit() {
		flushed, err := aggregator.Flush()
		if err != nil {
			return nil, err
		}
		closed = append(closed, flushed...)
	}
	return h.sequenced(closed[:min(len(closed), query.Limit())])
}

func (h *ImportedCandleHistory) feed(aggregator *domain.Aggregator, page, closed []domain.Candle, limit int) ([]domain.Candle, error) {
	for _, candle := range page {
		yielded, err := aggregator.Feed(candle)
		if err != nil {
			return nil, err
		}
		for _, version := range yielded {
			if version.IsClosed() {
				closed = append(closed, version)
			}
		}
		if len(closed) >= limit {
			break
		}
	}
	return closed, nil
}

func (h *ImportedCandleHistory) sequenced(candles []domain.Candle) ([]domain.Candle, error) {
	result := make([]domain.Candle, 0, len(candles))
	for _, candle := range candles {
		versioned, err := candle.WithSequence(importedSequence)
		if err != nil {
			return nil, err
		}
		result = append(result, versioned)
	}
	return result, nil
}
