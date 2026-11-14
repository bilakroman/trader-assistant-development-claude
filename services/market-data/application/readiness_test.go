package application

import (
	"context"
	"testing"
)

func TestReadinessCombinesChecks(t *testing.T) {
	cases := []struct {
		name   string
		loaded bool
		ping   error
		ready  bool
		checks map[string]string
	}{
		{"all ok", true, nil, true, map[string]string{"history": "ok", "kafka": "ok"}},
		{"history missing", false, nil, false, map[string]string{"history": "unavailable", "kafka": "ok"}},
		{"kafka down", true, errBroker, false, map[string]string{"history": "ok", "kafka": "unavailable"}},
	}
	for _, c := range cases {
		report := NewReadiness(fakeHistoryState{c.loaded}, fakePing{c.ping}).Check(context.Background())
		if report.Ready() != c.ready {
			t.Errorf("%s: ready=%v", c.name, report.Ready())
		}
		for name, state := range c.checks {
			if report.Checks()[name] != state {
				t.Errorf("%s: %s=%s", c.name, name, report.Checks()[name])
			}
		}
		wantStatus := StateUnavailable
		if c.ready {
			wantStatus = StateOK
		}
		if report.Status() != wantStatus {
			t.Errorf("%s: status %s", c.name, report.Status())
		}
	}
}
