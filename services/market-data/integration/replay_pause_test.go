//go:build integration

package integration

import (
	"encoding/json"
	"net/http"
	"testing"
	"time"
)

// postSource asks the source to pause or resume and returns the status and the validated state.
func (s *runningService) postSource(t *testing.T, action string) (int, string) {
	t.Helper()
	response, err := http.Post(s.baseURL+"/api/v1/source/"+action, "", nil)
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = response.Body.Close() }()
	var state sourceState
	if response.StatusCode == http.StatusOK {
		if err := json.NewDecoder(response.Body).Decode(&state); err != nil {
			t.Fatal(err)
		}
	}
	return response.StatusCode, state.State
}

func TestRule10APausedReplayPublishesNothingAndGoesOnWithoutGapOrRepeat(t *testing.T) {
	fixture := newReplayFixture(t)
	observed := newStream(t, fixture.instrument)
	service := fixture.start(t, replayEnv(slowRate, "from-start", nil))
	service.waitSource(t, fixture.source, finishDeadline, func(state sourceState) bool { return state.CursorTime != "" })

	status, paused := service.postSource(t, "pause")
	atPause := service.source(t, fixture.source)
	observed.drain(t)
	published := len(observed.messages)
	time.Sleep(settleWindow)
	observed.drain(t)
	afterPause := service.source(t, fixture.source)

	if status != http.StatusOK || paused != "paused" || atPause.State != "paused" || afterPause.CursorTime != atPause.CursorTime ||
		len(observed.messages) != published || published == 0 {
		t.Fatalf("pause: %d %s, cursor %s then %s, messages %d then %d", status, paused, atPause.CursorTime, afterPause.CursorTime, published, len(observed.messages))
	}
	if status, state := service.postSource(t, "resume"); status != http.StatusOK || state == "paused" {
		t.Fatalf("resume: %d %s", status, state)
	}
	service.waitFinished(t, fixture.source)
	if status, _ := service.postSource(t, "pause"); status != http.StatusConflict {
		t.Errorf("pause after the end: %d", status)
	}
	observed.collectUntil(t, observeTimeout, func(messages []message) bool {
		return len(messages) > 0 && messages[len(messages)-1].Payload.Timeframe == "H1" && messages[len(messages)-1].Payload.IsClosed
	})
	service.stop(t)

	assertReplayStream(t, observed.messages, fixture.rows)
	sequences := map[string]uint64{}
	for _, current := range observed.messages {
		timeframe := current.Payload.Timeframe
		if previous, seen := sequences[timeframe]; seen && current.Payload.Sequence != previous+1 {
			t.Errorf("%s: sequence %d after %d", timeframe, current.Payload.Sequence, previous)
		}
		sequences[timeframe] = current.Payload.Sequence
	}
}
