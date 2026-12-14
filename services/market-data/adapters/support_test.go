package adapters

import (
	"context"
	"sync"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

type fakeClock struct {
	mutex sync.Mutex
	now   time.Time
	waits []time.Duration
}

func (c *fakeClock) Now() time.Time {
	c.mutex.Lock()
	defer c.mutex.Unlock()
	return c.now
}

func (c *fakeClock) Waits() []time.Duration {
	c.mutex.Lock()
	defer c.mutex.Unlock()
	return append([]time.Duration(nil), c.waits...)
}

// Advance lets time pass without a wait.
func (c *fakeClock) Advance(d time.Duration) {
	c.mutex.Lock()
	defer c.mutex.Unlock()
	c.now = c.now.Add(d)
}

func (c *fakeClock) Wait(ctx context.Context, d time.Duration) error {
	if err := ctx.Err(); err != nil {
		return err
	}
	c.mutex.Lock()
	defer c.mutex.Unlock()
	c.waits = append(c.waits, d)
	c.now = c.now.Add(d)
	return nil
}

type fixedIDs struct{}

func (fixedIDs) NewID() string { return "00000000-0000-4000-8000-000000000001" }

func newGenerator(t *testing.T, steps int) *domain.Generator {
	t.Helper()
	instrument, _ := domain.NewInstrument("EURUSD")
	timeframe, _ := domain.NewTimeframe("M1")
	timeline, _ := domain.NewTimeline(time.Date(2026, 1, 5, 0, 0, 0, 0, time.UTC), timeframe)
	generator, err := domain.NewGenerator(42, instrument, timeframe, timeline, steps)
	if err != nil {
		t.Fatal(err)
	}
	return generator
}
