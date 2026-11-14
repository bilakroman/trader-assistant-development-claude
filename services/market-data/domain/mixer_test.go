package domain

import "testing"

func TestMixerIsDeterministicAndBounded(t *testing.T) {
	first, second := NewMixer(42), NewMixer(42)
	for index := uint64(0); index < 1000; index++ {
		value := first.Below(100, 3, index)
		if value >= 100 || value != second.Below(100, 3, index) {
			t.Fatalf("index %d: %d", index, value)
		}
	}
}

func TestMixerDependsOnSeedAndInputs(t *testing.T) {
	if NewMixer(1).Below(1<<62, 5) == NewMixer(2).Below(1<<62, 5) {
		t.Error("seed must change the output")
	}
	if NewMixer(1).Below(1<<62, 5, 6) == NewMixer(1).Below(1<<62, 6, 5) {
		t.Error("input order must change the output")
	}
}

// TestMixerGoldenValue pins the algorithm: a change would alter every generated history.
func TestMixerGoldenValue(t *testing.T) {
	if got := NewMixer(42).Below(1000000007, 1, 2, 3); got != 451197495 {
		t.Errorf("got %d", got)
	}
}
