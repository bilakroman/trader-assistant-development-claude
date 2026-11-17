package application

import "testing"

func TestSequenceCountersStartAtOnePerStream(t *testing.T) {
	counters := NewSequenceCounters()
	m1, m5 := testKey(t, "M1"), testKey(t, "M5")

	first, second, other := counters.Next(m1), counters.Next(m1), counters.Next(m5)

	if first != 1 || second != 2 || other != 1 {
		t.Errorf("got %d %d %d", first, second, other)
	}
}

func TestSequenceCountersContinueAfterRestore(t *testing.T) {
	counters := NewSequenceCounters()
	key := testKey(t, "M15")

	counters.Restore(key, 41)

	if got := counters.Next(key); got != 42 {
		t.Errorf("got %d", got)
	}
}
