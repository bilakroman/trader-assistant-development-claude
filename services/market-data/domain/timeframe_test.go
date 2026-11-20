package domain

import (
	"testing"
	"time"
)

func TestNewTimeframe(t *testing.T) {
	cases := map[string]time.Duration{"M1": time.Minute, "M5": 5 * time.Minute, "M15": 15 * time.Minute, "H1": time.Hour}
	for code, want := range cases {
		timeframe, err := NewTimeframe(code)
		if err != nil {
			t.Fatal(err)
		}
		if timeframe.Duration() != want || timeframe.String() != code {
			t.Errorf("%s: got %v %s", code, timeframe.Duration(), timeframe)
		}
	}
	if _, err := NewTimeframe("H4"); err == nil {
		t.Error("H4 must be rejected")
	}
}

func mustTimeframe(t *testing.T, code string) Timeframe {
	t.Helper()
	timeframe, err := NewTimeframe(code)
	if err != nil {
		t.Fatal(err)
	}
	return timeframe
}

func TestTimeframeAlignment(t *testing.T) {
	m5, m15 := mustTimeframe(t, "M5"), mustTimeframe(t, "M15")
	aligned := time.Date(2026, 1, 5, 0, 15, 0, 0, time.UTC)
	inside := aligned.Add(7*time.Minute + 30*time.Second)
	if !m5.Aligned(aligned) || !m15.Aligned(aligned) {
		t.Error("00:15 is aligned to M5 and M15")
	}
	if !m5.Aligned(aligned.Add(5*time.Minute)) || m15.Aligned(aligned.Add(5*time.Minute)) {
		t.Error("00:20 is aligned to M5 only")
	}
	if got := m5.AlignDown(inside); !got.Equal(aligned.Add(5 * time.Minute)) {
		t.Errorf("M5 interval of 00:22:30 starts at %s", got)
	}
	if got := m15.AlignDown(inside); !got.Equal(aligned) {
		t.Errorf("M15 interval of 00:22:30 starts at %s", got)
	}
}

func TestTimeframeCandleCountAndBase(t *testing.T) {
	cases := map[string]int{"M1": 1, "M5": 5, "M15": 15, "H1": 60}
	for code, want := range cases {
		timeframe := mustTimeframe(t, code)
		if timeframe.CandleCount() != want || timeframe.IsBase() != (code == "M1") {
			t.Errorf("%s: count %d base %v", code, timeframe.CandleCount(), timeframe.IsBase())
		}
	}
}

func TestTimeframeAlignUp(t *testing.T) {
	h1 := mustTimeframe(t, "H1")
	aligned := time.Date(2026, 1, 5, 10, 0, 0, 0, time.UTC)

	if got := h1.AlignUp(aligned); !got.Equal(aligned) {
		t.Errorf("an aligned instant stays: %s", got)
	}
	if got := h1.AlignUp(aligned.Add(time.Second)); !got.Equal(aligned.Add(time.Hour)) {
		t.Errorf("one second past the hour goes to the next: %s", got)
	}
}
