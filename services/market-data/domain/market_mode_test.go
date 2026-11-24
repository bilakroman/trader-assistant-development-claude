package domain

import "testing"

func TestNewMarketModeAcceptsGeneratorAndReplay(t *testing.T) {
	generator, errGenerator := NewMarketMode("generator")
	replay, errReplay := NewMarketMode("replay")

	if errGenerator != nil || errReplay != nil {
		t.Fatal(errGenerator, errReplay)
	}
	if generator.IsReplay() || !replay.IsReplay() || generator.String() != "generator" || replay.String() != "replay" {
		t.Error("mode flags are wrong")
	}
}

func TestMarketModeSourceFollowsTheMode(t *testing.T) {
	generator, _ := NewMarketMode("generator")
	replay, _ := NewMarketMode("replay")

	if generator.Source() != SourceSynthetic || replay.Source() != SourceHistdata {
		t.Errorf("sources %s %s", generator.Source(), replay.Source())
	}
}

func TestNewMarketModeRejectsOtherValues(t *testing.T) {
	for _, code := range []string{"", "other", "Replay"} {
		if _, err := NewMarketMode(code); err == nil {
			t.Errorf("%q must be rejected", code)
		}
	}
}
