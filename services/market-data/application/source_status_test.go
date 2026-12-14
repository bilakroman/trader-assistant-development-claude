package application

import (
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

func newStatus(t *testing.T, modeCode string) *SourceStatus {
	t.Helper()
	mode, err := domain.NewMarketMode(modeCode)
	if err != nil {
		t.Fatal(err)
	}
	instrument, _ := domain.NewInstrument("EURUSD")
	return NewSourceStatus(mode, instrument)
}

func TestSourceStatusOfAGeneratorNeverShowsACursorOrFinishes(t *testing.T) {
	status := newStatus(t, "generator")
	status.DataBounds(testStart, testStart.Add(time.Hour))
	status.Advance(testStart)
	status.Finish()

	snapshot := status.Snapshot()

	want := SourceSnapshot{Mode: "generator", Source: "synthetic", Instrument: "EURUSD", State: "running"}
	if snapshot != want {
		t.Errorf("got %+v", snapshot)
	}
}

func TestSourceStatusOfAReplayStartsRunningWithoutACursor(t *testing.T) {
	status := newStatus(t, "replay")
	status.DataBounds(testStart, testStart.Add(2*time.Hour))

	snapshot := status.Snapshot()

	if snapshot.State != "running" || snapshot.CursorTime != "" || snapshot.Source != "histdata" ||
		snapshot.DataFirstTime != "2026-01-05T00:00:00Z" || snapshot.DataLastTime != "2026-01-05T02:00:00Z" {
		t.Errorf("got %+v", snapshot)
	}
}

func TestSourceStatusFollowsTheCursorAndFinishes(t *testing.T) {
	status := newStatus(t, "replay")
	status.Advance(testStart.Add(3 * time.Minute))
	if got := status.Snapshot().CursorTime; got != "2026-01-05T00:03:00Z" {
		t.Errorf("cursor %q", got)
	}

	status.Finish()

	if got := status.Snapshot(); got.State != "finished" || got.CursorTime == "" {
		t.Errorf("finished state keeps the cursor: %+v", got)
	}
}

func TestSourceStatusRewindClearsCursorAndFinishedState(t *testing.T) {
	status := newStatus(t, "replay")
	status.Advance(testStart)
	status.Finish()

	status.Rewind()

	if got := status.Snapshot(); got.State != "running" || got.CursorTime != "" {
		t.Errorf("got %+v", got)
	}
}

func TestAPausedReplayReportsPausedUntilItIsResumedOrRewoundAndAFinishedOneStaysFinished(t *testing.T) {
	status := newStatus(t, "replay")

	status.Pause()
	paused := status.Snapshot().State
	status.Resume()
	resumed := status.Snapshot().State
	status.Pause()
	status.Rewind()
	rewound := status.Snapshot().State
	status.Finish()
	status.Pause()

	if paused != "paused" || resumed != "running" || rewound != "running" || status.Snapshot().State != "finished" || !status.Finished() {
		t.Errorf("%s %s %s %s", paused, resumed, rewound, status.Snapshot().State)
	}
}
