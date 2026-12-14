package entrypoints

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

const fixedID = "11111111-1111-4111-8111-111111111111"

type fixedIDs struct{}

func (fixedIDs) NewID() string { return fixedID }

type state bool

func (s state) HistoryLoaded() bool { return bool(s) }

type ping struct{ err error }

func (p ping) Ping(context.Context) error { return p.err }

type observation struct {
	method, route string
	status        int
}

type recordingObserver struct{ seen []observation }

func (o *recordingObserver) ObserveRequest(method, route string, status int, _ time.Duration) {
	o.seen = append(o.seen, observation{method, route, status})
}

func newRouter(t *testing.T, loaded bool, pingErr error) (http.Handler, *strings.Builder) {
	router, logs, _ := newObservedRouter(t, loaded, pingErr)
	return router, logs
}

func newObservedRouter(t *testing.T, loaded bool, pingErr error) (http.Handler, *strings.Builder, *recordingObserver) {
	t.Helper()
	store := adapters.NewMemoryCandleStore()
	instrument, _ := domain.NewInstrument("EURUSD")
	timeframe, _ := domain.NewTimeframe("M1")
	timeline, _ := domain.NewTimeline(testStart(), timeframe)
	generator, _ := domain.NewGenerator(42, instrument, timeframe, timeline, 4)
	for i := uint64(0); i < 400; i++ {
		candle, _ := generator.Candle(i, 4)
		versioned, _ := candle.WithSequence(i + 1)
		_ = store.Save(context.Background(), versioned)
	}
	served, _ := domain.NewServedStreams(instrument, []domain.Timeframe{timeframe})
	logs := &strings.Builder{}
	logger := slog.New(slog.NewJSONHandler(logs, nil))
	problems := NewProblemWriter()
	observer := &recordingObserver{}
	metricsBody := http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { _, _ = w.Write([]byte("up 1\n")) })
	source, imported := newReplayHandlers(t, "generator", problems, nil)
	router := NewRouter(
		NewCandlesHandler(application.NewCandleHistory(store, served), problems), source, nil, imported,
		NewHealthHandler(application.NewReadiness(state(loaded), ping{nil}, ping{pingErr})),
		metricsBody, problems, NewCorrelationMiddleware(fixedIDs{}, logger), NewRequestMetricsMiddleware(observer))
	return router, logs, observer
}

func get(router http.Handler, target string, headers map[string]string) *httptest.ResponseRecorder {
	request := httptest.NewRequest(http.MethodGet, target, nil)
	for name, value := range headers {
		request.Header.Set(name, value)
	}
	recorder := httptest.NewRecorder()
	router.ServeHTTP(recorder, request)
	return recorder
}

func decodeItems(t *testing.T, body io.Reader) []map[string]any {
	t.Helper()
	var list struct {
		Items []map[string]any `json:"items"`
	}
	if err := json.NewDecoder(body).Decode(&list); err != nil {
		t.Fatal(err)
	}
	return list.Items
}

func TestCandlesDefaultLimitIsMostRecent300(t *testing.T) {
	router, _ := newRouter(t, true, nil)
	response := get(router, "/api/v1/candles?instrument=EURUSD&timeframe=M1", nil)
	items := decodeItems(t, response.Body)
	if response.Code != 200 || len(items) != 300 || items[299]["sequence"] != float64(400) || items[0]["sequence"] != float64(101) {
		t.Errorf("code %d items %d", response.Code, len(items))
	}
	if response.Header().Get("Content-Type") != "application/json" {
		t.Error("content type")
	}
}

func TestCandlesRangeAndLimit(t *testing.T) {
	router, _ := newRouter(t, true, nil)
	response := get(router, "/api/v1/candles?instrument=EURUSD&timeframe=M1&from=2026-01-05T00:10:00Z&to=2026-01-05T00:20:00Z&limit=4", nil)
	items := decodeItems(t, response.Body)
	if len(items) != 4 || items[0]["open_time"] != "2026-01-05T00:16:00Z" || items[3]["open_time"] != "2026-01-05T00:19:00Z" {
		t.Errorf("items %v", items)
	}
}

func TestCandlesUnservedStreamIsNotFoundProblem(t *testing.T) {
	router, _ := newRouter(t, true, nil)
	for _, target := range []string{"/api/v1/candles?instrument=GBPUSD&timeframe=M1", "/api/v1/candles?instrument=EURUSD&timeframe=M5"} {
		response := get(router, target, nil)
		var body map[string]any
		_ = json.Unmarshal(response.Body.Bytes(), &body)
		if response.Code != 404 || response.Header().Get("Content-Type") != "application/problem+json" ||
			body["code"] != "NOT_FOUND" || body["retryable"] != false || body["correlation_id"] != fixedID {
			t.Errorf("%s: %d %s", target, response.Code, response.Body)
		}
	}
}

func TestMetricsEndpointIsServedAndLoggedAtDebugOnly(t *testing.T) {
	router, logs := newRouter(t, true, nil)

	response := get(router, "/metrics", nil)

	if response.Code != 200 || response.Body.String() != "up 1\n" || logs.Len() != 0 {
		t.Errorf("%d %q logs=%s", response.Code, response.Body, logs)
	}
}

func TestRequestsAreObservedWithTheirRoutePattern(t *testing.T) {
	router, _, observer := newObservedRouter(t, true, nil)

	get(router, candlesTarget, nil)
	get(router, "/nope", nil)
	get(router, "/api/v1/candles?timeframe=M1", nil)

	want := []observation{{"GET", "/api/v1/candles", 200}, {"GET", "unmatched", 404}, {"GET", "/api/v1/candles", 400}}
	if len(observer.seen) != len(want) {
		t.Fatalf("seen %v", observer.seen)
	}
	for position := range want {
		if observer.seen[position] != want[position] {
			t.Errorf("request %d: %v, want %v", position, observer.seen[position], want[position])
		}
	}
}

func TestCandlesValidationProblem(t *testing.T) {
	router, _ := newRouter(t, true, nil)
	response := get(router, "/api/v1/candles?timeframe=M1", nil)
	var body map[string]any
	_ = json.Unmarshal(response.Body.Bytes(), &body)
	if response.Code != 400 || response.Header().Get("Content-Type") != "application/problem+json" ||
		body["code"] != "VALIDATION_FAILED" || body["retryable"] != false || body["correlation_id"] != fixedID || body["status"] != float64(400) {
		t.Errorf("%d %s", response.Code, response.Body)
	}
}

func TestCorrelationIDIsPropagatedOrGeneratedAndLogged(t *testing.T) {
	router, logs := newRouter(t, true, nil)
	given := "22222222-2222-4222-8222-222222222222"
	if got := get(router, candlesTarget, map[string]string{CorrelationHeader: given}).Header().Get(CorrelationHeader); got != given {
		t.Errorf("propagated: %s", got)
	}
	if got := get(router, candlesTarget, nil).Header().Get(CorrelationHeader); got != fixedID {
		t.Errorf("generated: %s", got)
	}
	if got := get(router, candlesTarget, map[string]string{CorrelationHeader: "not-a-uuid"}).Header().Get(CorrelationHeader); got != fixedID {
		t.Errorf("invalid replaced: %s", got)
	}
	if !strings.Contains(logs.String(), `"correlation_id":"`+given+`"`) {
		t.Errorf("not logged: %s", logs)
	}
}

func TestServedRequestIsLoggedAtInfoWithPathTemplateStatusAndDuration(t *testing.T) {
	router, logs := newRouter(t, true, nil)
	get(router, candlesTarget, nil)
	var line map[string]any
	if err := json.Unmarshal([]byte(logs.String()), &line); err != nil {
		t.Fatalf("not one JSON line: %v: %s", err, logs)
	}
	if line["level"] != "INFO" || line["msg"] != "request served" || line["method"] != "GET" ||
		line["path_template"] != "/api/v1/candles" || line["status"] != float64(200) || line["correlation_id"] != fixedID {
		t.Errorf("unexpected line: %v", line)
	}
	if _, ok := line["duration_ms"]; !ok {
		t.Errorf("no duration: %v", line)
	}
}

func TestUnmatchedRequestIsLoggedWithoutItsRawPath(t *testing.T) {
	router, logs := newRouter(t, true, nil)
	get(router, "/scanner-probe", nil)
	if strings.Contains(logs.String(), "scanner-probe") || !strings.Contains(logs.String(), `"path_template":"unmatched"`) {
		t.Errorf("unexpected line: %s", logs)
	}
}

func TestHealthProbesAreLoggedAtDebugOnly(t *testing.T) {
	router, logs := newRouter(t, true, nil)
	get(router, "/health/live", nil)
	get(router, "/health/ready", nil)
	if logs.Len() != 0 {
		t.Errorf("probe logged at info: %s", logs)
	}
}

func TestUnknownRouteIsNotFoundProblem(t *testing.T) {
	router, _ := newRouter(t, true, nil)
	response := get(router, "/nope", nil)
	if response.Code != 404 || !strings.Contains(response.Body.String(), `"code":"NOT_FOUND"`) {
		t.Errorf("%d %s", response.Code, response.Body)
	}
}

func TestHealthEndpoints(t *testing.T) {
	ready, _ := newRouter(t, true, nil)
	if r := get(ready, "/health/live", nil); r.Code != 200 || !strings.Contains(r.Body.String(), `"ok"`) {
		t.Errorf("live %d", r.Code)
	}
	if r := get(ready, "/health/ready", nil); r.Code != 200 || !strings.Contains(r.Body.String(), `"history":"ok"`) {
		t.Errorf("ready %d %s", r.Code, r.Body)
	}
	for name, router := range map[string]http.Handler{"history": mustRouter(t, false, nil), "kafka": mustRouter(t, true, errors.New("down"))} {
		r := get(router, "/health/ready", nil)
		if r.Code != 503 || !strings.Contains(r.Body.String(), `"`+name+`":"unavailable"`) {
			t.Errorf("%s: %d %s", name, r.Code, r.Body)
		}
	}
}

func mustRouter(t *testing.T, loaded bool, err error) http.Handler {
	router, _ := newRouter(t, loaded, err)
	return router
}

func testStart() time.Time { return time.Date(2026, 1, 5, 0, 0, 0, 0, time.UTC) }

const candlesTarget = "/api/v1/candles?instrument=EURUSD&timeframe=M1"

func TestCandlesServeAStoredM3Stream(t *testing.T) {
	store := adapters.NewMemoryCandleStore()
	instrument, _ := domain.NewInstrument("EURUSD")
	m3, _ := domain.NewTimeframe("M3")
	price, _ := domain.NewPrice(108000)
	candle, err := domain.NewCandle(domain.CandleParts{
		Instrument: instrument, Timeframe: m3, OpenTime: testStart().Add(3 * time.Minute),
		Open: price, High: price, Low: price, Close: price, Closed: true, Source: domain.SourceSynthetic,
	})
	if err != nil {
		t.Fatal(err)
	}
	sequenced, _ := candle.WithSequence(1)
	_ = store.Save(context.Background(), sequenced)
	served, _ := domain.NewServedStreams(instrument, []domain.Timeframe{m3})
	problems := NewProblemWriter()
	source, imported := newReplayHandlers(t, "generator", problems, nil)
	router := NewRouter(NewCandlesHandler(application.NewCandleHistory(store, served), problems), source, nil, imported,
		NewHealthHandler(application.NewReadiness(state(true), ping{nil}, ping{nil})), http.NotFoundHandler(), problems,
		NewCorrelationMiddleware(fixedIDs{}, slog.New(slog.NewTextHandler(io.Discard, nil))), NewRequestMetricsMiddleware(&recordingObserver{}))

	response := get(router, "/api/v1/candles?instrument=EURUSD&timeframe=M3", nil)

	items := decodeItems(t, response.Body)
	if response.Code != 200 || len(items) != 1 || items[0]["timeframe"] != "M3" || items[0]["open_time"] != "2026-01-05T00:03:00Z" {
		t.Errorf("%d %s", response.Code, response.Body)
	}
}
