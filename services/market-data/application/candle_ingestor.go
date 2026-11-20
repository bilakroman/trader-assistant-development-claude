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
	if len(closing) > 0 {
		i.storeThenPublish(work, closing)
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

// ingest handles one M1 version together with the aggregated versions it causes: they are numbered, stored in one
// transaction and published in one request, in the order of rule 6 of streams.md (M1, then M5, M15, H1). One store
// and one publish per M1 candle instead of one per version is what lets a replay keep up with 100 candles a second
// (measured: a store takes about 3 ms and a publish about 4.5 ms on the target laptop). A graceful stop finishes the
// version in hand, so the store never lags the stream.
func (i *CandleIngestor) ingest(ctx context.Context, candle domain.Candle) error {
	aggregated, err := i.aggregation.Add(candle)
	if err != nil {
		return fmt.Errorf("aggregate: %w", err)
	}
	if i.storeThenPublish(context.WithoutCancel(ctx), append([]domain.Candle{candle}, aggregated...)) && candle.IsClosed() {
		i.metrics.BaseCandleClosed(candle.OpenTime())
		i.status.Advance(candle.OpenTime())
	}
	return nil
}

// storeThenPublish numbers the versions in order, stores them all or none, then publishes them in the same order.
// It reports whether they were stored.
func (i *CandleIngestor) storeThenPublish(ctx context.Context, versions []domain.Candle) bool {
	sequenced := make([]domain.Candle, 0, len(versions))
	for _, version := range versions {
		key := domain.NewStreamKey(version.Instrument(), version.Timeframe())
		versioned, err := version.WithSequence(i.counters.Next(key))
		if err != nil {
			i.logger.Error("sequence candle failed", "error", err.Error(), "stream", key.String())
			return false
		}
		sequenced = append(sequenced, versioned)
	}
	storeCtx, cancelStore := context.WithTimeout(ctx, storeTimeout)
	defer cancelStore()
	if err := i.store.SaveAll(storeCtx, sequenced); err != nil {
		i.metrics.StoreFailed()
		i.logger.Error("store failed", "error", err.Error(), "versions", len(sequenced),
			"stream", domain.NewStreamKey(sequenced[0].Instrument(), sequenced[0].Timeframe()).String(), "sequence", sequenced[0].Sequence())
		return false
	}
	i.publish(ctx, sequenced)
	return true
}

func (i *CandleIngestor) publish(ctx context.Context, versions []domain.Candle) {
	// A publish failure must not stop the feed; the versions are already stored.
	publishCtx, cancel := context.WithTimeout(ctx, publishTimeout)
	defer cancel()
	if err := i.publisher.PublishAll(publishCtx, versions); err != nil {
		i.logger.Error("publish failed", "error", err.Error(), "versions", len(versions),
			"timeframe", versions[0].Timeframe().String(), "sequence", versions[0].Sequence())
		return
	}
	for _, version := range versions {
		i.metrics.CandlePublished(version.Timeframe())
		if version.IsClosed() {
			i.logger.Info("candle closed", "timeframe", version.Timeframe().String(),
				"open_time", version.OpenTime().Format(OpenTimeLayout), "sequence", version.Sequence())
		}
	}
}
