package application

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"time"

	"trader-assistant/market-data/domain"
)

// ErrNoImportedData means the instrument of the replay has no rows in the imported data (rule 1 of the replay).
var ErrNoImportedData = errors.New("no imported candles")

// ReplayStartup is the start-up of the replay: it checks the imported data, applies the restart policy (rule 2) and
// builds the aggregated candles that are missing (rule 9). It never reads more of the imported data than its bounds.
type ReplayStartup struct {
	imported ImportedCandles
	store    CandleStore
	served   domain.ServedStreams
	counters *SequenceCounters
	status   *SourceStatus
	backfill *AggregateBackfill
	policy   domain.RestartPolicy
	start    time.Time
	logger   *slog.Logger
}

// NewReplayStartup wires the startup. start is the configured REPLAY_START_TIME; the zero time means the first
// imported candle.
func NewReplayStartup(imported ImportedCandles, store CandleStore, served domain.ServedStreams, counters *SequenceCounters,
	status *SourceStatus, backfill *AggregateBackfill, policy domain.RestartPolicy, start time.Time, logger *slog.Logger) *ReplayStartup {
	return &ReplayStartup{
		imported: imported, store: store, served: served, counters: counters, status: status, backfill: backfill,
		policy: policy, start: start.UTC(), logger: logger,
	}
}

// Load returns the open time from which the replay reads the imported candles.
func (r *ReplayStartup) Load(ctx context.Context) (time.Time, error) {
	instrument := r.served.Instrument()
	first, last, found, err := r.imported.Bounds(ctx, instrument)
	if err != nil {
		return time.Time{}, fmt.Errorf("read the bounds of the imported data: %w", err)
	}
	if !found {
		return time.Time{}, fmt.Errorf("%s: %w: run `make import-histdata` first", instrument, ErrNoImportedData)
	}
	r.status.DataBounds(first, last)
	if err := r.restoreCounters(ctx); err != nil {
		return time.Time{}, err
	}
	if r.policy.Continues() {
		next, resumed, err := r.resume(ctx)
		if err != nil || resumed {
			return next, err
		}
	}
	return r.startOver(ctx, first)
}

// resume continues after the last M1 candle that was published; it reports false when none is stored.
func (r *ReplayStartup) resume(ctx context.Context) (time.Time, bool, error) {
	cursor, found, err := r.store.LatestClosedOpenTime(ctx, r.baseKey())
	if err != nil {
		return time.Time{}, false, fmt.Errorf("find the replay cursor: %w", err)
	}
	if !found {
		return time.Time{}, false, nil
	}
	if err := r.backfill.Run(ctx); err != nil {
		return time.Time{}, false, err
	}
	r.status.Advance(cursor)
	r.logger.Info("replay continues", "cursor", cursor.Format(OpenTimeLayout))
	return cursor.Add(domain.BaseTimeframeDuration), true, nil
}

// startOver erases the published candles of the instrument, keeps the sequences and begins at the start time.
func (r *ReplayStartup) startOver(ctx context.Context, first time.Time) (time.Time, error) {
	if err := r.store.EraseInstrument(ctx, r.served.Instrument()); err != nil {
		return time.Time{}, fmt.Errorf("erase the replayed candles: %w", err)
	}
	r.status.Rewind()
	begin := first
	if r.start.After(first) {
		begin = r.start
	}
	r.logger.Info("replay starts from the beginning", "from", begin.Format(OpenTimeLayout))
	return begin, nil
}

func (r *ReplayStartup) restoreCounters(ctx context.Context) error {
	for _, key := range r.served.Keys() {
		highest, err := r.store.MaxSequence(ctx, key)
		if err != nil {
			return fmt.Errorf("read highest sequence of %s: %w", key, err)
		}
		r.counters.Restore(key, highest)
	}
	return nil
}

func (r *ReplayStartup) baseKey() domain.StreamKey {
	return domain.NewStreamKey(r.served.Instrument(), r.served.Timeframes()[0])
}
