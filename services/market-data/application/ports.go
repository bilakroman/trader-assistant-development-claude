// Package application holds the use cases of market-data and the ports they need.
package application

import (
	"context"
	"time"

	"trader-assistant/market-data/domain"
)

// MarketDataProvider is the boundary where a real provider is attached later.
type MarketDataProvider interface {
	// History returns the closed M1 candles available when the store is empty, oldest first.
	History() ([]domain.Candle, error)
	// Live emits M1 candle versions from the candle that opens at from, at the provider's pace,
	// until ctx ends, then closes the channel.
	Live(ctx context.Context, from time.Time) <-chan domain.Candle
}

// CandleStore keeps the latest version of each candle.
type CandleStore interface {
	// Save stores a version; an existing version with the same identity is replaced only by a higher sequence.
	Save(ctx context.Context, candle domain.Candle) error
	// SaveAll stores many versions at once, all or none.
	SaveAll(ctx context.Context, candles []domain.Candle) error
	// Query returns the matching candles ordered by open time ascending.
	Query(ctx context.Context, query CandleQuery) ([]domain.Candle, error)
	// MaxSequence returns the highest stored sequence of the stream, 0 when it has none.
	MaxSequence(ctx context.Context, key domain.StreamKey) (uint64, error)
	// LatestClosedOpenTime returns the open time of the newest closed candle of the stream.
	LatestClosedOpenTime(ctx context.Context, key domain.StreamKey) (time.Time, bool, error)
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

// StoreHealth tells whether the candle store is reachable.
type StoreHealth interface {
	Ping(ctx context.Context) error
}

// HistoryState tells whether the initial history has been loaded.
type HistoryState interface {
	HistoryLoaded() bool
}

// IngestMetrics receives the counters of the ingestion loop.
type IngestMetrics interface {
	// CandlePublished counts one published version.
	CandlePublished(timeframe domain.Timeframe)
	// StoreFailed counts one failed store operation.
	StoreFailed()
	// BaseCandleClosed records that a closed M1 candle was stored.
	BaseCandleClosed()
}
