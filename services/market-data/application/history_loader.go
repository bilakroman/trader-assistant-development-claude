package application

import (
	"context"
	"fmt"
	"log/slog"
	"time"

	"trader-assistant/market-data/domain"
)

// HistoryLoader is the start-up of the generator: an empty store receives the generated history and its aggregates,
// a non-empty store is resumed and gets the aggregated timeframes it lacks. It publishes nothing. The sequence
// counters continue from every sequence ever assigned, also by another source.
type HistoryLoader struct {
	history    GeneratedHistory
	store      CandleStore
	served     domain.ServedStreams
	counters   *SequenceCounters
	logger     *slog.Logger
	baseKey    domain.StreamKey
	aggregated []domain.Timeframe
	backfill   *AggregateBackfill
}

// NewHistoryLoader wires the loader.
func NewHistoryLoader(history GeneratedHistory, store CandleStore, served domain.ServedStreams, counters *SequenceCounters,
	backfill *AggregateBackfill, logger *slog.Logger) (*HistoryLoader, error) {
	base, err := domain.NewTimeframe("M1")
	if err != nil {
		return nil, err
	}
	return &HistoryLoader{
		history: history, backfill: backfill, store: store, served: served, counters: counters, logger: logger,
		baseKey: domain.NewStreamKey(served.Instrument(), base), aggregated: served.Aggregated(),
	}, nil
}

// Load prepares the store and the sequence counters and returns the open time of the first live M1 candle.
func (l *HistoryLoader) Load(ctx context.Context) (time.Time, error) {
	if err := l.restoreCounters(ctx); err != nil {
		return time.Time{}, err
	}
	latest, found, err := l.store.LatestClosedOpenTime(ctx, l.baseKey)
	if err != nil {
		return time.Time{}, fmt.Errorf("find last closed candle: %w", err)
	}
	if !found {
		return l.generate(ctx)
	}
	if err := l.backfill.Run(ctx); err != nil {
		return time.Time{}, err
	}
	next := latest.Add(domain.BaseTimeframeDuration)
	l.logger.Info("history found, resuming", "next_open_time", next.Format(OpenTimeLayout))
	return next, nil
}

func (l *HistoryLoader) generate(ctx context.Context) (time.Time, error) {
	history, err := l.history.History()
	if err != nil {
		return time.Time{}, fmt.Errorf("generate history: %w", err)
	}
	if len(history) == 0 {
		return time.Time{}, domain.NewValidationError("history", "the generator returned no candles")
	}
	rows := make([]domain.Candle, 0, len(history)*(1+len(l.aggregated)))
	aggregation, err := NewCandleAggregation(l.aggregated)
	if err != nil {
		return time.Time{}, err
	}
	finals := make(map[domain.Timeframe]domain.Candle)
	for _, candle := range history {
		versioned, err := l.versioned(candle)
		if err != nil {
			return time.Time{}, err
		}
		rows = append(rows, versioned)
		results, err := aggregation.Add(versioned)
		if err != nil {
			return time.Time{}, err
		}
		for _, result := range results {
			if previous, held := finals[result.Timeframe()]; held && !previous.OpenTime().Equal(result.OpenTime()) {
				if rows, err = l.appendVersioned(rows, previous); err != nil {
					return time.Time{}, err
				}
			}
			finals[result.Timeframe()] = result
		}
	}
	for _, timeframe := range l.aggregated {
		var err error
		if rows, err = l.appendVersioned(rows, finals[timeframe]); err != nil {
			return time.Time{}, err
		}
	}
	if err := l.store.SaveAll(ctx, rows); err != nil {
		return time.Time{}, fmt.Errorf("store history: %w", err)
	}
	l.logger.Info("history generated", "m1_candles", len(history), "rows", len(rows))
	last := history[len(history)-1]
	return last.OpenTime().Add(domain.BaseTimeframeDuration), nil
}

func (l *HistoryLoader) appendVersioned(rows []domain.Candle, candle domain.Candle) ([]domain.Candle, error) {
	versioned, err := l.versioned(candle)
	if err != nil {
		return nil, err
	}
	return append(rows, versioned), nil
}

func (l *HistoryLoader) versioned(candle domain.Candle) (domain.Candle, error) {
	key := domain.NewStreamKey(candle.Instrument(), candle.Timeframe())
	versioned, err := candle.WithSequence(l.counters.Next(key))
	if err != nil {
		return domain.Candle{}, fmt.Errorf("sequence candle: %w", err)
	}
	return versioned, nil
}

func (l *HistoryLoader) restoreCounters(ctx context.Context) error {
	for _, key := range l.served.Keys() {
		highest, err := l.store.MaxSequence(ctx, key)
		if err != nil {
			return fmt.Errorf("read highest sequence of %s: %w", key, err)
		}
		l.counters.Restore(key, highest)
	}
	return nil
}
