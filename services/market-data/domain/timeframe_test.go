package domain

import (
	"testing"
	"time"
)

func TestNewTimeframe(t *testing.T) {
	cases := map[string]time.Duration{"M1": time.Minute, "M5": 5 * time.Minute, "M15": 15 * time.Minute}
	for code, want := range cases {
		timeframe, err := NewTimeframe(code)
		if err != nil {
			t.Fatal(err)
		}
		if timeframe.Duration() != want || timeframe.String() != code {
			t.Errorf("%s: got %v %s", code, timeframe.Duration(), timeframe)
		}
	}
	if _, err := NewTimeframe("H1"); err == nil {
		t.Error("H1 must be rejected")
	}
}
