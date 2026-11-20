package application

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"sync/atomic"
	"time"

	"trader-assistant/market-data/domain"
)

const (
	publishTimeout = 5 * time.Second
	storeTimeout   = 5 * time.Second
	// primeLimit is the number of M1 candles of the longest served interval (H1).
	primeLimit = 60
)

// ErrNotPrepared is returned when Run is called before Prepare.
var ErrNotPrepared = errors.New("history is not loaded")

// CandleIngestor moves M1 candle versions from the feed into the store and the stream and derives the aggregated
// candles: each version is stored, then published, then aggregated. The same loop serves the generator and the replay.
type CandleIngestor struct {
	feed        CandleFeed
	startup     FeedStartup
	store       CandleStore
	publisher   CandlePublisher
	aggregation *CandleAggregation
	counters    *SequenceCounters
	metrics     IngestMetrics
	served      domain.ServedStreams
	status      *SourceStatus
	logger      *slog.Logger
	next        time.Time
	prepared    atomic.Bool
}

// NewCandleIngestor wires the ingestor; counters are shared with the startup.
func NewCandleIngestor(feed CandleFeed, startup FeedStartup, store CandleStore, publisher CandlePublisher,
	counters *SequenceCounters, metrics IngestMetrics, served domain.ServedStreams, status *SourceStatus, logger *slog.Logger) (*CandleIngestor, error) {
	aggregation, err := NewCandleAggregation(served.Aggregated())
	if err != nil {
		return nil, err
	}
	return &CandleIngestor{
		feed: feed, startup: startup, store: store, publisher: publisher, aggregation: aggregation,
		counters: counters, metrics: metrics, served: served, status: status, logger: logger,
	}, nil
}

// Prepare brings the store to the starting position of the feed and primes the aggregation with the stored M1
// candles of the intervals in progress.
func (i *CandleIngestor) Prepare(ctx context.Context) error {
	next, err := i.startup.Load(ctx)
	if err != nil {
		return fmt.Errorf("prepare feed: %w", err)
	}
	if err := i.primeAggregation(ctx, next); err != nil {
		return err
	}
	i.next = next
	i.prepared.Store(true)
	return nil
}

// HistoryLoaded tells whether Prepare has completed.
func (i *CandleIngestor) HistoryLoaded() bool {
	return i.prepared.Load()
}

// Run stores and publishes every version of the feed until ctx ends or the data ends. At the end of the data the
// pending aggregates are closed and the source becomes finished (rule 9 of streams.md); the process stays alive.
func (i *CandleIngestor) Run(ctx context.Context) error {
	if !i.prepared.Load() {
		return ErrNotPrepared
	}
	for candle := range i.feed.Live(ctx, i.next) {
		if err := i.ingest(ctx, candle); err != nil {
			return err
		}
	}
	if err := i.feed.Err(); err != nil {
		return fmt.Errorf("feed: %w", err)
	}
	if ctx.Err() != nil || !i.status.EndsWithData() {
		return nil
	}
	return i.finish(ctx)
}

func (i *CandleIngestor) finish(ctx context.Context) error {
	work := context.WithoutCancel(ctx)
	closing, err := i.aggregation.Flush()
	if err != nil {
		return fmt.Errorf("flush aggregation: %w", err)
	}
	for _, version := range closing {
		i.storeThenPublish(work, version)
	}
	i.status.Finish()
	i.metrics.DataFinished()
	i.logger.Info("data finished", "closed_aggregates", len(closing))
	return nil
}

func (i *CandleIngestor) primeAggregation(ctx context.Context, next time.Time) error {
	aggregated := i.served.Aggregated()
	if len(aggregated) == 0 {
		return nil
	}
	longest := aggregated[0]
	for _, timeframe := range aggregated {
		if timeframe.Duration() > longest.Duration() {
			longest = timeframe
		}
	}
	from := longest.AlignDown(next)
	if from.Equal(next) {
		return nil
	}
	query, err := NewCandleRangeQuery(domain.NewStreamKey(i.served.Instrument(), baseTimeframe(i.served)), from, next, primeLimit)
	if err != nil {
		return err
	}
	candles, err := i.store.Query(ctx, query)
	if err != nil {
		return fmt.Errorf("read the interval in progress: %w", err)
	}
	for _, candle := range candles {
		if _, err := i.aggregation.Add(candle); err != nil {
			return fmt.Errorf("prime aggregation: %w", err)
		}
	}
	return nil
}

func baseTimeframe(served domain.ServedStreams) domain.Timeframe {
	return served.Timeframes()[0]
}

// ingest handles one M1 version. A graceful stop finishes the version in hand, so the store never lags the stream.
func (i *CandleIngestor) ingest(ctx context.Context, candle domain.Candle) error {
	work := context.WithoutCancel(ctx)
	stored, ok := i.storeThenPublish(work, candle)
	if !ok {
		return nil
	}
	if stored.IsClosed() {
		i.metrics.BaseCandleClosed(stored.OpenTime())
		i.status.Advance(stored.OpenTime())
	}
	aggregated, err := i.aggregation.Add(stored)
	if err != nil {
		return fmt.Errorf("aggregate: %w", err)
	}
	for _, version := range aggregated {
		i.storeThenPublish(work, version)
	}
	return nil
}

func (i *CandleIngestor) storeThenPublish(ctx context.Context, candle domain.Candle) (domain.Candle, bool) {
	key := domain.NewStreamKey(candle.Instrument(), candle.Timeframe())
	versioned, err := candle.WithSequence(i.counters.Next(key))
	if err != nil {
		i.logger.Error("sequence candle failed", "error", err.Error(), "stream", key.String())
		return domain.Candle{}, false
	}
	storeCtx, cancelStore := context.WithTimeout(ctx, storeTimeout)
	defer cancelStore()
	if err := i.store.Save(storeCtx, versioned); err != nil {
		i.metrics.StoreFailed()
		i.logger.Error("store failed", "error", err.Error(), "stream", key.String(), "sequence", versioned.Sequence())
		return domain.Candle{}, false
	}
	i.publish(ctx, versioned)
	return versioned, true
}

func (i *CandleIngestor) publish(ctx context.Context, candle domain.Candle) {
	// A publish failure must not stop the feed; the version is already stored.
	publishCtx, cancel := context.WithTimeout(ctx, publishTimeout)
	defer cancel()
	if err := i.publisher.Publish(publishCtx, candle); err != nil {
		i.logger.Error("publish failed", "error", err.Error(), "timeframe", candle.Timeframe().String(), "sequence", candle.Sequence())
		return
	}
	i.metrics.CandlePublished(candle.Timeframe())
	if candle.IsClosed() {
		i.logger.Info("candle closed", "timeframe", candle.Timeframe().String(),
			"open_time", candle.OpenTime().Format(OpenTimeLayout), "sequence", candle.Sequence())
	}
}
