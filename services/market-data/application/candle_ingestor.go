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
	primeLimit     = 15
)

// ErrNotPrepared is returned when Run is called before Prepare.
var ErrNotPrepared = errors.New("history is not loaded")

// CandleIngestor moves M1 candle versions from the provider into the store and the stream and derives the
// aggregated candles: each version is stored, then published, then aggregated (behaviour 3 of the design).
type CandleIngestor struct {
	provider    MarketDataProvider
	loader      *HistoryLoader
	store       CandleStore
	publisher   CandlePublisher
	aggregation *CandleAggregation
	counters    *SequenceCounters
	metrics     IngestMetrics
	served      domain.ServedStreams
	logger      *slog.Logger
	next        time.Time
	prepared    atomic.Bool
}

// NewCandleIngestor wires the ingestor; counters are shared with the loader.
func NewCandleIngestor(provider MarketDataProvider, loader *HistoryLoader, store CandleStore, publisher CandlePublisher,
	counters *SequenceCounters, metrics IngestMetrics, served domain.ServedStreams, logger *slog.Logger) (*CandleIngestor, error) {
	aggregation, err := NewCandleAggregation(served.Aggregated())
	if err != nil {
		return nil, err
	}
	return &CandleIngestor{
		provider: provider, loader: loader, store: store, publisher: publisher, aggregation: aggregation,
		counters: counters, metrics: metrics, served: served, logger: logger,
	}, nil
}

// Prepare loads or resumes the history and primes the aggregation with the M1 candles of the interval in progress.
func (i *CandleIngestor) Prepare(ctx context.Context) error {
	next, err := i.loader.Load(ctx)
	if err != nil {
		return fmt.Errorf("load history: %w", err)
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

// Run stores and publishes every live version until the provider stops.
func (i *CandleIngestor) Run(ctx context.Context) error {
	if !i.prepared.Load() {
		return ErrNotPrepared
	}
	for candle := range i.provider.Live(ctx, i.next) {
		if err := i.ingest(ctx, candle); err != nil {
			return err
		}
	}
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
		i.metrics.BaseCandleClosed()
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
