package adapters

import (
	"context"
	"time"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

// SyntheticProvider drives the Generator at the pace set by the Clock. It is the
// only place that knows the data is generated.
type SyntheticProvider struct {
	generator      *domain.Generator
	historyCandles uint64
	interval       time.Duration
	clock          application.Clock
}

// NewSyntheticProvider creates the provider; interval is the real time per candle.
func NewSyntheticProvider(generator *domain.Generator, historyCandles uint64, interval time.Duration, clock application.Clock) (*SyntheticProvider, error) {
	if interval <= 0 {
		return nil, domain.NewValidationError("interval", "must be positive")
	}
	return &SyntheticProvider{generator: generator, historyCandles: historyCandles, interval: interval, clock: clock}, nil
}

// History returns closed candles 0..H-1.
func (p *SyntheticProvider) History() ([]domain.Candle, error) {
	history := make([]domain.Candle, 0, p.historyCandles)
	for index := uint64(0); index < p.historyCandles; index++ {
		candle, err := p.generator.Candle(index, p.generator.StepsPerCandle())
		if err != nil {
			return nil, err
		}
		history = append(history, candle)
	}
	return history, nil
}

// Live emits versions of the candles that open at from and later, spread evenly over each interval;
// the last version of a candle is the closed one. A time that is no candle open time yields no candles.
func (p *SyntheticProvider) Live(ctx context.Context, from time.Time) <-chan domain.Candle {
	out := make(chan domain.Candle)
	first, err := p.generator.IndexAt(from)
	if err != nil {
		close(out)
		return out
	}
	go p.emit(ctx, first, out)
	return out
}

func (p *SyntheticProvider) emit(ctx context.Context, first uint64, out chan<- domain.Candle) {
	defer close(out)
	started := p.clock.Now()
	steps := p.generator.StepsPerCandle()
	for index := first; ; index++ {
		for step := 1; step <= steps; step++ {
			offset := time.Duration(index-first)*p.interval + p.interval*time.Duration(step)/time.Duration(steps)
			if wait := started.Add(offset).Sub(p.clock.Now()); wait > 0 {
				if p.clock.Wait(ctx, wait) != nil {
					return
				}
			}
			candle, err := p.generator.Candle(index, step)
			if err != nil {
				return
			}
			select {
			case out <- candle:
			case <-ctx.Done():
				return
			}
		}
	}
}
