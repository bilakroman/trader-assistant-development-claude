package adapters

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"

	"trader-assistant/market-data/domain"
)

func runningFor(t *testing.T, body string, status int, instrument string) bool {
	t.Helper()
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/v1/source" {
			t.Errorf("path %s", r.URL.Path)
		}
		w.WriteHeader(status)
		_, _ = w.Write([]byte(body))
	}))
	defer server.Close()
	asked, _ := domain.NewInstrument(instrument)

	running, err := NewMarketDataSourceClient(server.URL+"/").Running(context.Background(), asked)

	if err != nil {
		t.Fatal(err)
	}
	return running
}

func TestRule7ARunningReplayOfTheInstrumentIsReported(t *testing.T) {
	body := `{"mode":"replay","source":"histdata","instrument":"EURUSD","state":"running"}`

	if !runningFor(t, body, 200, "EURUSD") {
		t.Error("the replay of EURUSD is running")
	}
	if runningFor(t, body, 200, "GBPUSD") {
		t.Error("another instrument is not affected")
	}
}

func TestRule7APausedReplayOfTheInstrumentIsReportedAsRunning(t *testing.T) {
	body := `{"mode":"replay","source":"histdata","instrument":"EURUSD","state":"paused"}`

	if !runningFor(t, body, 200, "EURUSD") {
		t.Error("a paused replay must refuse the import")
	}
}

func TestRule7AFinishedReplayAGeneratorAndOtherAnswersAreNotRunningReplays(t *testing.T) {
	cases := map[string]struct {
		body   string
		status int
	}{
		"finished":  {`{"mode":"replay","instrument":"EURUSD","state":"finished"}`, 200},
		"generator": {`{"mode":"generator","instrument":"EURUSD","state":"running"}`, 200},
		"error":     {`{"mode":"replay","instrument":"EURUSD","state":"running"}`, 500},
		"garbage":   {`not json`, 200},
	}
	for name, c := range cases {
		if runningFor(t, c.body, c.status, "EURUSD") {
			t.Errorf("%s must not count as a running replay", name)
		}
	}
}

func TestRule7AnUnreachableMarketDataIsNotRunning(t *testing.T) {
	server := httptest.NewServer(http.NotFoundHandler())
	address := server.URL
	server.Close()
	instrument, _ := domain.NewInstrument("EURUSD")

	running, err := NewMarketDataSourceClient(address).Running(context.Background(), instrument)

	if err != nil || running {
		t.Errorf("running=%v err=%v", running, err)
	}
}
