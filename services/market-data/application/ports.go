// Package application holds the use cases of market-data and the ports they need.
package application

import (
	"context"
	"time"

	"trader-assistant/market-data/domain"
)

// CandleFeed yields M1 candle versions in order and at its own pace: the generator or the replay of imported data.
type CandleFeed interface {
	// Live emits M1 candle versions from the candle that opens at from until ctx ends or the data ends, then closes
	// the channel. A generator never runs out of data.
	Live(ctx context.Context, from time.Time) <-chan domain.Candle
	// Err tells, once the channel is closed, why the feed stopped other than by the end of the data or by ctx.
	Err() error
}

// GeneratedHistory produces the closed M1 candles with which an empty store of the generator is filled.
type GeneratedHistory interface {
	// History returns the closed M1 candles, oldest first.
	History() ([]domain.Candle, error)
}

// FeedStartup brings the store, the sequence counters and the source state to the starting position of a feed.
type FeedStartup interface {
	// Load prepares the start and returns the open time of the first M1 candle to feed.
	Load(ctx context.Context) (time.Time, error)
}

// ImportedCandles reads the M1 candles imported from CSV files. It reads nothing else.
type ImportedCandles interface {
	// Bounds returns the open times of the first and the last imported candle; found is false without any.
	Bounds(ctx context.Context, instrument domain.Instrument) (first, last time.Time, found bool, err error)
	// From returns up to limit candles with open_time >= from, oldest first.
	From(ctx context.Context, instrument domain.Instrument, from time.Time, limit int) ([]domain.Candle, error)
	// Between returns up to limit candles with from <= open_time < to, oldest first.
	Between(ctx context.Context, instrument domain.Instrument, from, to time.Time, limit int) ([]domain.Candle, error)
}

// CandleStore keeps the latest version of each candle of the active source (the source of the configured mode).
type CandleStore interface {
	// Save stores a version; an existing version with the same identity is replaced only by a higher sequence.
	Save(ctx context.Context, candle domain.Candle) error
	// SaveAll stores many versions at once, all or none.
	SaveAll(ctx context.Context, candles []domain.Candle) error
	// Query returns the matching candles ordered by open time ascending.
	Query(ctx context.Context, query CandleQuery) ([]domain.Candle, error)
	// Following returns up to limit candles of the stream with open_time >= from, oldest first.
	Following(ctx context.Context, key domain.StreamKey, from time.Time, limit int) ([]domain.Candle, error)
	// EraseInstrument deletes the candles of every timeframe of the instrument; the sequences are kept.
	EraseInstrument(ctx context.Context, instrument domain.Instrument) error
	// MaxSequence returns the highest sequence ever assigned in the stream, by any source; 0 when it has none.
	MaxSequence(ctx context.Context, key domain.StreamKey) (uint64, error)
	// LatestClosedOpenTime returns the open time of the newest closed candle of the stream.
	LatestClosedOpenTime(ctx context.Context, key domain.StreamKey) (time.Time, bool, error)
}

// CandlePublisher sends candle versions to the stream.
type CandlePublisher interface {
	// Publish sends one version and waits for the broker's acknowledgement.
	Publish(ctx context.Context, candle domain.Candle) error
	// PublishAll sends the versions in one request, in the given order, and waits for the acknowledgement.
	PublishAll(ctx context.Context, candles []domain.Candle) error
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
	// BaseCandleClosed records that the closed M1 candle that opens at openTime was stored and published.
	BaseCandleClosed(openTime time.Time)
	// DataFinished records that the data ended and the pending aggregates were closed.
	DataFinished()
}
