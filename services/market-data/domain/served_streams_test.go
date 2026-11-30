package domain

import "testing"

func newServed(t *testing.T, codes ...string) ServedStreams {
	t.Helper()
	instrument, _ := NewInstrument("EURUSD")
	var timeframes []Timeframe
	for _, code := range codes {
		timeframes = append(timeframes, mustTimeframe(t, code))
	}
	served, err := NewServedStreams(instrument, timeframes)
	if err != nil {
		t.Fatal(err)
	}
	return served
}

func TestServedStreamsAlwaysIncludeM1AndKeepTheFinestFirst(t *testing.T) {
	served := newServed(t, "M15", "M5", "M15")

	codes := ""
	for _, timeframe := range served.Timeframes() {
		codes += timeframe.String() + " "
	}
	if codes != "M1 M5 M15 " {
		t.Errorf("timeframes %q", codes)
	}
	if len(served.Aggregated()) != 2 || served.Instrument().String() != "EURUSD" || len(served.Keys()) != 3 {
		t.Errorf("aggregated %d keys %d", len(served.Aggregated()), len(served.Keys()))
	}
}

func TestServedStreamsAggregateInThePublicationOrderOfRuleSix(t *testing.T) {
	served := newServed(t, "H1", "M15", "M1", "M5", "M3")

	codes := ""
	for _, timeframe := range served.Aggregated() {
		codes += timeframe.String() + " "
	}
	if codes != "M3 M5 M15 H1 " {
		t.Errorf("aggregated %q", codes)
	}
}

func TestServedStreamsServes(t *testing.T) {
	served := newServed(t, "M5")
	eurusd, _ := NewInstrument("EURUSD")
	gbpusd, _ := NewInstrument("GBPUSD")

	cases := []struct {
		instrument Instrument
		code       string
		want       bool
	}{
		{eurusd, "M1", true}, {eurusd, "M5", true}, {eurusd, "M15", false}, {gbpusd, "M1", false},
	}
	for _, c := range cases {
		if got := served.Serves(NewStreamKey(c.instrument, mustTimeframe(t, c.code))); got != c.want {
			t.Errorf("%s %s: %v", c.instrument, c.code, got)
		}
	}
}

func TestStreamKeyRendersKafkaKey(t *testing.T) {
	instrument, _ := NewInstrument("EURUSD")
	key := NewStreamKey(instrument, mustTimeframe(t, "M15"))
	if key.String() != "EURUSD:M15" || key.Instrument() != instrument || key.Timeframe().String() != "M15" {
		t.Errorf("key %s", key)
	}
}
