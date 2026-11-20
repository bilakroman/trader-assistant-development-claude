package application

import (
	"context"
	"fmt"
	"log/slog"
	"time"

	"trader-assistant/market-data/domain"
)

const (
	backfillPageSize  = 1000
	backfillBatchSize = 500
)

// AggregateBackfill builds the aggregated timeframes that are served but have no stored candle yet (for example H1
// after the upgrade from iteration 2) from the stored M1 candles of the active source. It never reads imported data
// and publishes nothing. The last candle of a timeframe stays open when its interval is not complete.
type AggregateBackfill struct {
	store    CandleStore
	served   domain.ServedStreams
	counters *SequenceCounters
	logger   *slog.Logger
}

// NewAggregateBackfill wires the backfill; the counters are the ones that number the live candles.
func NewAggregateBackfill(store CandleStore, served domain.ServedStreams, counters *SequenceCounters, logger *slog.Logger) *AggregateBackfill {
	return &AggregateBackfill{store: store, served: served, counters: counters, logger: logger}
}

// Run fills every served aggregated timeframe that has no candle stored at all.
func (b *AggregateBackfill) Run(ctx context.Context) error {
	for _, timeframe := range b.served.Aggregated() {
		stored, err := b.store.Following(ctx, domain.NewStreamKey(b.served.Instrument(), timeframe), time.Time{}, 1)
		if err != nil {
			return fmt.Errorf("check %s candles: %w", timeframe, err)
		}
		if len(stored) > 0 {
			continue
		}
		if err := b.build(ctx, timeframe); err != nil {
			return fmt.Errorf("build %s candles: %w", timeframe, err)
		}
	}
	return nil
}

func (b *AggregateBackfill) build(ctx context.Context, timeframe domain.Timeframe) error {
	aggregator, err := domain.NewAggregator(timeframe)
	if err != nil {
		return err
	}
	baseKey := domain.NewStreamKey(b.served.Instrument(), b.served.Timeframes()[0])
	var (
		batch   []domain.Candle
		pending *domain.Candle
		built   int
	)
	from := time.Time{}
	for {
		page, err := b.store.Following(ctx, baseKey, from, backfillPageSize)
		if err != nil {
			return fmt.Errorf("read M1 candles: %w", err)
		}
		for _, candle := range page {
			yielded, err := aggregator.Feed(candle)
			if err != nil {
				return err
			}
			for _, version := range yielded {
				if !version.IsClosed() {
					open := version
					pending = &open
					continue
				}
				pending = nil
				if batch, err = b.appendSequenced(ctx, batch, version); err != nil {
					return err
				}
				built++
			}
		}
		if len(page) < backfillPageSize {
			break
		}
		from = page[len(page)-1].OpenTime().Add(domain.BaseTimeframeDuration)
	}
	if pending != nil {
		var err error
		if batch, err = b.appendSequenced(ctx, batch, *pending); err != nil {
			return err
		}
		built++
	}
	if err := b.store.SaveAll(ctx, batch); err != nil {
		return fmt.Errorf("store %s candles: %w", timeframe, err)
	}
	b.logger.Info("aggregated candles built from stored M1 candles", "timeframe", timeframe.String(), "candles", built)
	return nil
}

// appendSequenced numbers the version and adds it to the batch; a full batch is stored first.
func (b *AggregateBackfill) appendSequenced(ctx context.Context, batch []domain.Candle, version domain.Candle) ([]domain.Candle, error) {
	if len(batch) >= backfillBatchSize {
		if err := b.store.SaveAll(ctx, batch); err != nil {
			return nil, fmt.Errorf("store %s candles: %w", version.Timeframe(), err)
		}
		batch = batch[:0]
	}
	key := domain.NewStreamKey(version.Instrument(), version.Timeframe())
	sequenced, err := version.WithSequence(b.counters.Next(key))
	if err != nil {
		return nil, err
	}
	return append(batch, sequenced), nil
}
