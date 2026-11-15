// Package adapters implements the application ports: clock, memory store, synthetic provider, Kafka publisher, logging.
package adapters

import (
	"context"
	"time"
)

// SystemClock is the wall clock.
type SystemClock struct{}

// NewSystemClock creates the wall clock.
func NewSystemClock() *SystemClock { return &SystemClock{} }

// Now returns the current time.
func (*SystemClock) Now() time.Time { return time.Now() }

// Wait sleeps for d or until ctx ends.
func (*SystemClock) Wait(ctx context.Context, d time.Duration) error {
	timer := time.NewTimer(d)
	defer timer.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-timer.C:
		return nil
	}
}
