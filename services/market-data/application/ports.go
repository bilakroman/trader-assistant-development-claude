// Package application holds the use cases of market-data and the ports they need.
package application

import (
	"context"
	"time"

	"trader-assistant/market-data/domain"
)

// MarketDataProvider is the boundary where a real provider is attached later.
type MarketDataProvider interface {
	// History returns the closed candles available at startup, oldest first.
	History() ([]domain.Candle, error)
	// Live emits candle versions at the provider's pace until ctx ends, then closes the channel.
	Live(ctx context.Context) <-chan domain.Candle
}

// CandleStore keeps the latest version of each candle.
type CandleStore interface {
	// Append stores a version; it replaces the stored version with the same open time.
	Append(candle domain.Candle)
	// Query returns the matching candles ordered by open time ascending.
	Query(query CandleQuery) []domain.Candle
}

// CandlePublisher sends candle versions to the stream.
type CandlePublisher interface {
	Publish(ctx context.Context, candle domain.Candle) error
}

// Clock is the source of time; it is injected so tests never use real time.
type Clock interface {
	Now() time.Time
	// Wait blocks for d or until ctx ends, in which case it returns the context error.
	Wait(ctx context.Context, d time.Duration) error
}

// PublisherHealth tells whether the stream producer is connected.
type PublisherHealth interface {
	Ping(ctx context.Context) error
}

// HistoryState tells whether the initial history has been loaded.
type HistoryState interface {
	HistoryLoaded() bool
}
