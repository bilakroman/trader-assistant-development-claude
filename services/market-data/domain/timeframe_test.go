package domain

import (
	"strings"
	"testing"
	"time"
)

func TestNewTimeframe(t *testing.T) {
	cases := map[string]time.Duration{"M1": time.Minute, "M3": 3 * time.Minute, "M5": 5 * time.Minute, "M15": 15 * time.Minute, "H1": time.Hour}
	for code, want := range cases {
		timeframe, err := NewTimeframe(code)
		if err != nil {
			t.Fatal(err)
		}
		if timeframe.Duration() != want || timeframe.String() != code {
			t.Errorf("%s: got %v %s", code, timeframe.Duration(), timeframe)
		}
	}
	for _, code := range []string{"H4", "M2", "m3", ""} {
		if _, err := NewTimeframe(code); err == nil {
			t.Errorf("%q must be rejected", code)
		}
	}
}

func TestTimeframeCodesListTheContractEnumFinestFirst(t *testing.T) {
	if got := strings.Join(TimeframeCodes(), ","); got != "M1,M3,M5,M15,H1" {
		t.Errorf("codes %s", got)
	}
}

func TestTimeframeFiner(t *testing.T) {
	m1, m3, m5 := mustTimeframe(t, "M1"), mustTimeframe(t, "M3"), mustTimeframe(t, "M5")
	if !m1.Finer(m3) || !m3.Finer(m5) || m5.Finer(m3) || m3.Finer(m3) {
		t.Error("M1 < M3 < M5 by duration")
	}
}

func TestM3AlignsToMinutesDivisibleByThree(t *testing.T) {
	m3 := mustTimeframe(t, "M3")
	cases := map[time.Time]time.Time{
		time.Date(2026, 1, 5, 10, 5, 30, 0, time.UTC):   time.Date(2026, 1, 5, 10, 3, 0, 0, time.UTC),
		time.Date(2026, 1, 5, 10, 59, 0, 0, time.UTC):   time.Date(2026, 1, 5, 10, 57, 0, 0, time.UTC),
		time.Date(2026, 1, 5, 11, 0, 0, 0, time.UTC):    time.Date(2026, 1, 5, 11, 0, 0, 0, time.UTC),
		time.Date(2026, 3, 1, 0, 1, 0, 0, time.UTC):     time.Date(2026, 3, 1, 0, 0, 0, 0, time.UTC),
		time.Date(2026, 12, 31, 23, 58, 0, 0, time.UTC): time.Date(2026, 12, 31, 23, 57, 0, 0, time.UTC),
	}
	for instant, want := range cases {
		if got := m3.AlignDown(instant); !got.Equal(want) {
			t.Errorf("M3 interval of %s starts at %s, want %s", instant, got, want)
		}
	}
	if m3.CandleCount() != 3 || !m3.Aligned(time.Date(2026, 1, 5, 10, 3, 0, 0, time.UTC)) || m3.Aligned(time.Date(2026, 1, 5, 10, 4, 0, 0, time.UTC)) {
		t.Error("M3 holds three M1 candles and starts at minutes divisible by 3")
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
