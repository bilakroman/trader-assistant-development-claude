package adapters

import (
	"context"
	"time"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

// replayBatchSize is the most rows read from imported_candles at once (rule 3 of the replay).
const replayBatchSize = 1000

// replayBuffer lets candles that are due pile up while the store and the broker catch up; the ingestion handles
// the backlog in batches, and the pace of the feed is unaffected.
const replayBuffer = 256

// ReplayFeed yields the imported M1 candles of one instrument in order, perSecond candles per second. Candle n is due
// n/perSecond seconds after the start, measured on the clock (monotonic for the system clock), so the pace does not
// drift; a rate of 0 means no pauses.
type ReplayFeed struct {
	imported   application.ImportedCandles
	instrument domain.Instrument
	perSecond  uint64
	clock      application.Clock
	failure    error
}

// NewReplayFeed creates the feed.
func NewReplayFeed(imported application.ImportedCandles, instrument domain.Instrument, perSecond uint64, clock application.Clock) *ReplayFeed {
	return &ReplayFeed{imported: imported, instrument: instrument, perSecond: perSecond, clock: clock}
}

// Live emits the imported candles that open at or after from; the channel closes after the last imported candle,
// when ctx ends, or when reading fails (see Err).
func (f *ReplayFeed) Live(ctx context.Context, from time.Time) <-chan domain.Candle {
	out := make(chan domain.Candle, replayBuffer)
	go f.emit(ctx, from, out)
	return out
}

// Err tells why the last Live ended other than by the end of the data or by its context.
func (f *ReplayFeed) Err() error {
	return f.failure
}

func (f *ReplayFeed) emit(ctx context.Context, from time.Time, out chan<- domain.Candle) {
	defer close(out)
	started := f.clock.Now()
	var sent uint64
	for cursor := from; ; {
		batch, err := f.imported.From(ctx, f.instrument, cursor, replayBatchSize)
		if err != nil {
			if ctx.Err() == nil {
				f.failure = err
			}
			return
		}
		for _, candle := range batch {
			if !f.waitForTurn(ctx, started, sent) {
				return
			}
			select {
			case out <- candle:
				sent++
			case <-ctx.Done():
				return
			}
		}
		if len(batch) == 0 {
			return
		}
		cursor = batch[len(batch)-1].OpenTime().Add(domain.BaseTimeframeDuration)
	}
}

// waitForTurn pauses until candle number `sent` is due; it returns false when ctx ended meanwhile.
func (f *ReplayFeed) waitForTurn(ctx context.Context, started time.Time, sent uint64) bool {
	if f.perSecond == 0 {
		return ctx.Err() == nil
	}
	due := started.Add(time.Duration(sent) * time.Second / time.Duration(f.perSecond))
	if wait := due.Sub(f.clock.Now()); wait > 0 {
		return f.clock.Wait(ctx, wait) == nil
	}
	return ctx.Err() == nil
}
