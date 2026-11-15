package domain

import (
	"testing"
	"time"
)

func TestTimelineOpenTime(t *testing.T) {
	start := time.Date(2026, 1, 5, 0, 0, 0, 0, time.UTC)
	timeframe, _ := NewTimeframe("M1")
	timeline, err := NewTimeline(start, timeframe)
	if err != nil {
		t.Fatal(err)
	}
	want := time.Date(2026, 1, 5, 1, 30, 0, 0, time.UTC)
	if got := timeline.OpenTime(90); !got.Equal(want) {
		t.Errorf("OpenTime(90) = %v, want %v", got, want)
	}
	if got := timeline.OpenTime(0); !got.Equal(start) {
		t.Errorf("OpenTime(0) = %v, want %v", got, start)
	}
}

func TestNewTimelineRequiresStart(t *testing.T) {
	timeframe, _ := NewTimeframe("M1")
	if _, err := NewTimeline(time.Time{}, timeframe); err == nil {
		t.Error("zero start must be rejected")
	}
}
