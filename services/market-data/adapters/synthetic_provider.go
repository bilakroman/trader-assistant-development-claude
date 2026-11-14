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

// Live emits versions of candles H, H+1, ... spread evenly over each interval; the last is the closed version.
func (p *SyntheticProvider) Live(ctx context.Context) <-chan domain.Candle {
	out := make(chan domain.Candle)
	go p.emit(ctx, out)
	return out
}

func (p *SyntheticProvider) emit(ctx context.Context, out chan<- domain.Candle) {
	defer close(out)
	started := p.clock.Now()
	steps := p.generator.StepsPerCandle()
	for index := p.historyCandles; ; index++ {
		for step := 1; step <= steps; step++ {
			offset := time.Duration(index-p.historyCandles)*p.interval + p.interval*time.Duration(step)/time.Duration(steps)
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
