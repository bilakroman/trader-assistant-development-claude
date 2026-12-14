package entrypoints

import (
	"context"
	"encoding/json"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

type memoryImported struct{ candles []domain.Candle }

func (m memoryImported) Bounds(context.Context, domain.Instrument) (time.Time, time.Time, bool, error) {
	if len(m.candles) == 0 {
		return time.Time{}, time.Time{}, false, nil
	}
	return m.candles[0].OpenTime(), m.candles[len(m.candles)-1].OpenTime(), true, nil
}

func (m memoryImported) From(ctx context.Context, instrument domain.Instrument, from time.Time, limit int) ([]domain.Candle, error) {
	return m.Between(ctx, instrument, from, from.AddDate(100, 0, 0), limit)
}

func (m memoryImported) Between(_ context.Context, _ domain.Instrument, from, to time.Time, limit int) ([]domain.Candle, error) {
	var matches []domain.Candle
	for _, candle := range m.candles {
		if !candle.OpenTime().Before(from) && candle.OpenTime().Before(to) && len(matches) < limit {
			matches = append(matches, candle)
		}
	}
	return matches, nil
}

func importedMinutes(t *testing.T, count int) []domain.Candle {
	t.Helper()
	instrument, _ := domain.NewInstrument("EURUSD")
	m1, _ := domain.NewTimeframe("M1")
	candles := make([]domain.Candle, 0, count)
	for minute := 0; minute < count; minute++ {
		price, _ := domain.NewPrice(108000 + int64(minute))
		candle, err := domain.NewCandle(domain.CandleParts{
			Instrument: instrument, Timeframe: m1, OpenTime: testStart().Add(time.Duration(minute) * time.Minute),
			Open: price, High: price, Low: price, Close: price, Closed: true, Source: domain.SourceHistdata,
		})
		if err != nil {
			t.Fatal(err)
		}
		candles = append(candles, candle)
	}
	return candles
}

func newReplayHandlers(t *testing.T, modeCode string, problems *ProblemWriter, candles []domain.Candle) (*SourceHandler, *ImportedCandlesHandler) {
	source, imported, _ := newReplayHandlersWithStatus(t, modeCode, problems, candles)
	return source, imported
}

func newReplayHandlersWithStatus(t *testing.T, modeCode string, problems *ProblemWriter, candles []domain.Candle) (*SourceHandler, *ImportedCandlesHandler, *application.SourceStatus) {
	t.Helper()
	mode, err := domain.NewMarketMode(modeCode)
	if err != nil {
		t.Fatal(err)
	}
	instrument, _ := domain.NewInstrument("EURUSD")
	status := application.NewSourceStatus(mode, instrument)
	return NewSourceHandler(status), NewImportedCandlesHandler(application.NewImportedCandleHistory(memoryImported{candles: candles}, mode), problems), status
}

func newReplayRouter(t *testing.T, modeCode string, candles []domain.Candle) (http.Handler, *application.SourceStatus) {
	t.Helper()
	problems := NewProblemWriter()
	source, imported, status := newReplayHandlersWithStatus(t, modeCode, problems, candles)
	metrics := http.HandlerFunc(func(http.ResponseWriter, *http.Request) {})
	quiet := slog.New(slog.NewTextHandler(io.Discard, nil))
	replay := NewReplayControlHandler(application.NewReplayControl(status, quiet), problems)
	router := NewRouter(nil, source, replay, imported, nil, metrics, problems, NewCorrelationMiddleware(fixedIDs{}, quiet), NewRequestMetricsMiddleware(&recordingObserver{}))
	return router, status
}

func decodeObject(t *testing.T, recorder *httptest.ResponseRecorder) map[string]any {
	t.Helper()
	var body map[string]any
	if err := json.Unmarshal(recorder.Body.Bytes(), &body); err != nil {
		t.Fatalf("%v: %s", err, recorder.Body)
	}
	return body
}

func TestSourceOfAGeneratorHasNoCursorAndIsRunning(t *testing.T) {
	router, _ := newReplayRouter(t, "generator", nil)

	response := get(router, "/api/v1/source", nil)

	body := decodeObject(t, response)
	if response.Code != 200 || body["mode"] != "generator" || body["source"] != "synthetic" || body["instrument"] != "EURUSD" ||
		body["state"] != "running" || body["cursor_time"] != nil || body["data_first_time"] != nil {
		t.Errorf("%d %v", response.Code, body)
	}
}

func TestSourceOfAReplayReportsCursorBoundsAndTheEnd(t *testing.T) {
	router, status := newReplayRouter(t, "replay", nil)
	status.DataBounds(testStart(), testStart().Add(2*time.Hour))
	status.Advance(testStart().Add(5 * time.Minute))

	running := decodeObject(t, get(router, "/api/v1/source", nil))
	status.Finish()
	finished := decodeObject(t, get(router, "/api/v1/source", nil))

	if running["state"] != "running" || running["cursor_time"] != "2026-01-05T00:05:00Z" ||
		running["data_first_time"] != "2026-01-05T00:00:00Z" || running["data_last_time"] != "2026-01-05T02:00:00Z" || running["source"] != "histdata" {
		t.Errorf("running %v", running)
	}
	if finished["state"] != "finished" {
		t.Errorf("finished %v", finished)
	}
}

func TestImportedCandlesReturnTheFullRangeRegardlessOfTheCursor(t *testing.T) {
	router, _ := newReplayRouter(t, "replay", importedMinutes(t, 12))

	response := get(router, "/internal/v1/imported-candles?instrument=EURUSD&timeframe=M5&from=2026-01-05T00:00:00Z&to=2026-01-05T01:00:00Z", nil)

	items := decodeItems(t, response.Body)
	if response.Code != 200 || len(items) != 3 || items[0]["source"] != "histdata" || items[2]["open_time"] != "2026-01-05T00:10:00Z" || items[0]["is_closed"] != true {
		t.Errorf("%d %v", response.Code, items)
	}
}

func TestImportedCandlesGeneratorModeIsNotFound(t *testing.T) {
	router, _ := newReplayRouter(t, "generator", importedMinutes(t, 3))

	response := get(router, "/internal/v1/imported-candles?instrument=EURUSD&timeframe=M1&from=2026-01-05T00:00:00Z&to=2026-01-05T01:00:00Z", nil)

	if body := decodeObject(t, response); response.Code != 404 || body["code"] != "NOT_FOUND" || body["correlation_id"] != fixedID {
		t.Errorf("%d %v", response.Code, body)
	}
}

func TestImportedCandlesOfAnUnknownInstrumentAreNotFound(t *testing.T) {
	router, _ := newReplayRouter(t, "replay", nil)

	response := get(router, "/internal/v1/imported-candles?instrument=GBPUSD&timeframe=M1&from=2026-01-05T00:00:00Z&to=2026-01-05T01:00:00Z", nil)

	if body := decodeObject(t, response); response.Code != 404 || body["code"] != "NOT_FOUND" {
		t.Errorf("%d %v", response.Code, body)
	}
}

func TestImportedCandlesNeedFromAndTo(t *testing.T) {
	router, _ := newReplayRouter(t, "replay", importedMinutes(t, 3))

	for _, target := range []string{
		"/internal/v1/imported-candles?instrument=EURUSD&timeframe=M1&to=2026-01-05T01:00:00Z",
		"/internal/v1/imported-candles?instrument=EURUSD&timeframe=M1&from=2026-01-05T00:00:00Z",
		"/internal/v1/imported-candles?instrument=EURUSD&timeframe=M1&from=2026-01-05T00:00:00Z&to=2026-01-05T01:00:00Z&limit=5001",
	} {
		response := get(router, target, nil)
		if body := decodeObject(t, response); response.Code != 400 || body["code"] != "VALIDATION_FAILED" {
			t.Errorf("%s: %d %v", target, response.Code, body)
		}
	}
}

func TestImportedCandlesReturnAtMostTheLimitOldestFirst(t *testing.T) {
	router, _ := newReplayRouter(t, "replay", importedMinutes(t, 30))

	response := get(router, "/internal/v1/imported-candles?instrument=EURUSD&timeframe=M1&from=2026-01-05T00:00:00Z&to=2026-01-05T01:00:00Z&limit=4", nil)

	items := decodeItems(t, response.Body)
	if len(items) != 4 || items[0]["open_time"] != "2026-01-05T00:00:00Z" || items[3]["open_time"] != "2026-01-05T00:03:00Z" {
		t.Errorf("%v", items)
	}
}

func TestImportedCandlesServeM3AggregatedFromTheImportedM1Candles(t *testing.T) {
	router, _ := newReplayRouter(t, "replay", importedMinutes(t, 8))

	response := get(router, "/internal/v1/imported-candles?instrument=EURUSD&timeframe=M3&from=2026-01-05T00:00:00Z&to=2026-01-05T01:00:00Z", nil)

	items := decodeItems(t, response.Body)
	if response.Code != 200 || len(items) != 3 {
		t.Fatalf("%d %s", response.Code, response.Body)
	}
	for position, want := range []string{"2026-01-05T00:00:00Z", "2026-01-05T00:03:00Z", "2026-01-05T00:06:00Z"} {
		if items[position]["open_time"] != want || items[position]["timeframe"] != "M3" || items[position]["is_closed"] != true {
			t.Errorf("item %d: %v", position, items[position])
		}
	}
}

func post(router http.Handler, target string) *httptest.ResponseRecorder {
	recorder := httptest.NewRecorder()
	router.ServeHTTP(recorder, httptest.NewRequest(http.MethodPost, target, nil))
	return recorder
}

func TestPauseAndResumeAnswerTheSourceStateAndAreIdempotent(t *testing.T) {
	router, status := newReplayRouter(t, "replay", nil)
	status.Advance(testStart().Add(5 * time.Minute))

	for _, step := range []struct{ target, state string }{
		{"/api/v1/source/pause", "paused"},
		{"/api/v1/source/pause", "paused"},
		{"/api/v1/source/resume", "running"},
		{"/api/v1/source/resume", "running"},
	} {
		response := post(router, step.target)
		body := decodeObject(t, response)
		if response.Code != 200 || body["state"] != step.state || body["cursor_time"] != "2026-01-05T00:05:00Z" ||
			response.Header().Get("Content-Type") != "application/json" {
			t.Errorf("%s: %d %v", step.target, response.Code, body)
		}
	}
}

func TestPauseAndResumeOfAGeneratorOrAFinishedReplayAreAConflict(t *testing.T) {
	generator, _ := newReplayRouter(t, "generator", nil)
	finished, status := newReplayRouter(t, "replay", nil)
	status.Finish()

	for name, router := range map[string]http.Handler{"generator": generator, "finished": finished} {
		for _, target := range []string{"/api/v1/source/pause", "/api/v1/source/resume"} {
			response := post(router, target)
			body := decodeObject(t, response)
			if response.Code != 409 || body["code"] != "CONFLICT" || body["correlation_id"] != fixedID || body["retryable"] != false {
				t.Errorf("%s %s: %d %v", name, target, response.Code, body)
			}
		}
	}
}

func TestPauseWithGetIsNotFound(t *testing.T) {
	router, _ := newReplayRouter(t, "replay", nil)

	response := get(router, "/api/v1/source/pause", nil)

	if response.Code != 404 {
		t.Errorf("%d", response.Code)
	}
}
