package adapters

import (
	"context"
	"testing"
	"time"
)

func TestSystemClockWaitAndCancel(t *testing.T) {
	clock := NewSystemClock()
	if clock.Now().IsZero() {
		t.Error("Now")
	}
	if err := clock.Wait(context.Background(), time.Millisecond); err != nil {
		t.Error(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if err := clock.Wait(ctx, time.Hour); err == nil {
		t.Error("cancelled wait must fail")
	}
}
