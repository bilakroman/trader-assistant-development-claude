package domain

import (
	"strings"
	"testing"
	"time"
)

func newTestGenerator(t *testing.T, seed uint64, steps int) *Generator {
	t.Helper()
	instrument, _ := NewInstrument("EURUSD")
	timeframe, _ := NewTimeframe("M1")
	timeline, err := NewTimeline(time.Date(2026, 1, 5, 0, 0, 0, 0, time.UTC), timeframe)
	if err != nil {
		t.Fatal(err)
	}
	generator, err := NewGenerator(seed, instrument, timeframe, timeline, steps)
	if err != nil {
		t.Fatal(err)
	}
	return generator
}

func mustCandle(t *testing.T, generator *Generator, index uint64, step int) Candle {
	t.Helper()
	candle, err := generator.Candle(index, step)
	if err != nil {
		t.Fatal(err)
	}
	return candle
}

func TestNewGeneratorRejectsNoSteps(t *testing.T) {
	instrument, _ := NewInstrument("EURUSD")
	timeframe, _ := NewTimeframe("M1")
	timeline, _ := NewTimeline(time.Unix(0, 0), timeframe)
	if _, err := NewGenerator(1, instrument, timeframe, timeline, 0); err == nil {
		t.Error("zero steps must be rejected")
	}
}

func TestGeneratorRejectsStepOutOfRange(t *testing.T) {
	generator := newTestGenerator(t, 42, 4)
	for _, step := range []int{0, 5, -1} {
		if _, err := generator.Candle(0, step); err == nil {
			t.Errorf("step %d must be rejected", step)
		}
	}
	if generator.StepsPerCandle() != 4 {
		t.Error("StepsPerCandle")
	}
}

// TestGeneratorGoldenCandle pins the output across processes and Go versions.
func TestGeneratorGoldenCandle(t *testing.T) {
	candle := mustCandle(t, newTestGenerator(t, 42, 4), 0, 4)
	got := strings.Join([]string{candle.Open().String(), candle.High().String(), candle.Low().String(), candle.Close().String()}, " ")
	if got != "1.07848 1.07904 1.07772 1.07832" {
		t.Errorf("got %q", got)
	}
}

func TestGeneratorIsDeterministic(t *testing.T) {
	first, second := newTestGenerator(t, 42, 4), newTestGenerator(t, 42, 4)
	for index := uint64(0); index < 200; index++ {
		for step := 1; step <= 4; step++ {
			if mustCandle(t, first, index, step) != mustCandle(t, second, index, step) {
				t.Fatalf("candle %d step %d differs", index, step)
			}
		}
	}
}

func TestGeneratorSeedChangesOutput(t *testing.T) {
	differs := false
	for index := uint64(0); index < 20; index++ {
		if mustCandle(t, newTestGenerator(t, 42, 4), index, 4) != mustCandle(t, newTestGenerator(t, 7, 4), index, 4) {
			differs = true
		}
	}
	if !differs {
		t.Error("seed 7 must differ from seed 42")
	}
}

func TestGeneratorContinuityBoundsAndFormat(t *testing.T) {
	generator := newTestGenerator(t, 42, 4)
	previous := mustCandle(t, generator, 0, 4)
	for index := uint64(1); index < 3000; index++ {
		candle := mustCandle(t, generator, index, 4)
		if candle.Open() != previous.Close() {
			t.Fatalf("candle %d open %s != previous close %s", index, candle.Open(), previous.Close())
		}
		if !candle.OpenTime().Equal(previous.OpenTime().Add(time.Minute)) {
			t.Fatalf("candle %d open time not contiguous", index)
		}
		for _, price := range []Price{candle.Open(), candle.High(), candle.Low(), candle.Close()} {
			if price.Points() < 107000 || price.Points() > 109000 {
				t.Fatalf("price %s out of bounds", price)
			}
			if text := price.String(); len(text) != 7 || text[1] != '.' {
				t.Fatalf("price %q is not rendered with 5 decimals", text)
			}
		}
		previous = candle
	}
}

func TestGeneratorVersionsExpandAndCloseOnLastStep(t *testing.T) {
	generator := newTestGenerator(t, 42, 4)
	for index := uint64(0); index < 200; index++ {
		var previous Candle
		for step := 1; step <= 4; step++ {
			candle := mustCandle(t, generator, index, step)
			if candle.IsClosed() != (step == 4) {
				t.Fatalf("candle %d step %d closed flag", index, step)
			}
			if candle.Source() != SourceSynthetic {
				t.Fatal("source")
			}
			if step > 1 && (candle.High().Points() < previous.High().Points() || candle.Low().Points() > previous.Low().Points() || candle.Open() != previous.Open()) {
				t.Fatalf("candle %d step %d does not expand the previous version", index, step)
			}
			previous = candle
		}
	}
}
