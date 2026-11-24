package adapters

import (
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

func scrape(t *testing.T, metrics *PrometheusMetrics) string {
	t.Helper()
	recorder := httptest.NewRecorder()
	metrics.Handler().ServeHTTP(recorder, httptest.NewRequest(http.MethodGet, "/metrics", nil))
	body, err := io.ReadAll(recorder.Body)
	if err != nil {
		t.Fatal(err)
	}
	return string(body)
}

func newMetrics(t *testing.T, clock *fakeClock) *PrometheusMetrics {
	return newMetricsOfMode(t, clock, "generator")
}

func newMetricsOfMode(t *testing.T, clock *fakeClock, modeCode string) *PrometheusMetrics {
	t.Helper()
	m5, _ := domain.NewTimeframe("M5")
	mode, _ := domain.NewMarketMode(modeCode)
	metrics, err := NewPrometheusMetrics(clock, []domain.Timeframe{m5}, mode)
	if err != nil {
		t.Fatal(err)
	}
	return metrics
}

func TestMetricsExposeTheServiceCountersAndRuntimeMetrics(t *testing.T) {
	metrics := newMetrics(t, &fakeClock{now: time.Unix(1000, 0)})
	m5, _ := domain.NewTimeframe("M5")

	metrics.CandlePublished(m5)
	metrics.CandlePublished(m5)
	metrics.StoreFailed()
	metrics.ObserveRequest("GET", "/api/v1/candles", 200, 20*time.Millisecond)
	body := scrape(t, metrics)

	for _, want := range []string{
		`candles_published_total{timeframe="M5"} 2`,
		`candle_store_errors_total 1`,
		`http_requests_total{method="GET",route="/api/v1/candles",status="200"} 1`,
		`http_request_duration_seconds_count{method="GET",route="/api/v1/candles",status="200"} 1`,
		`go_goroutines`,
		`last_closed_candle_age_seconds`,
	} {
		if !strings.Contains(body, want) {
			t.Errorf("missing %q", want)
		}
	}
}

func TestLastClosedCandleAgeCountsFromTheLastClosedCandle(t *testing.T) {
	clock := &fakeClock{now: time.Unix(1000, 0)}
	metrics := newMetrics(t, clock)
	clock.now = time.Unix(1030, 0)
	if body := scrape(t, metrics); !strings.Contains(body, "last_closed_candle_age_seconds 30") {
		t.Errorf("age since start: %s", body)
	}

	metrics.BaseCandleClosed(time.Unix(900, 0))
	clock.now = time.Unix(1032, 0)

	if body := scrape(t, metrics); !strings.Contains(body, "last_closed_candle_age_seconds 2") {
		t.Errorf("age since close: %s", body)
	}
}

func TestGeneratorModeHasNoReplayMetrics(t *testing.T) {
	body := scrape(t, newMetrics(t, &fakeClock{now: time.Unix(1000, 0)}))

	for _, unwanted := range []string{"replay_cursor_timestamp_seconds", "replay_candles_published_total", "replay_finished"} {
		if strings.Contains(body, unwanted) {
			t.Errorf("%s belongs to replay mode", unwanted)
		}
	}
}

func TestReplayModeReportsTheCursorTheCountAndTheEndAndNotTheCandleAge(t *testing.T) {
	metrics := newMetricsOfMode(t, &fakeClock{now: time.Unix(1000, 0)}, "replay")
	if body := scrape(t, metrics); !strings.Contains(body, "replay_finished 0") || !strings.Contains(body, "replay_cursor_timestamp_seconds 0") {
		t.Errorf("initial replay metrics: %s", body)
	}

	metrics.BaseCandleClosed(time.Unix(1736899200, 0))
	metrics.BaseCandleClosed(time.Unix(1736899260, 0))
	metrics.DataFinished()
	body := scrape(t, metrics)

	for _, want := range []string{"replay_candles_published_total 2", "replay_cursor_timestamp_seconds 1.73689926e+09", "replay_finished 1"} {
		if !strings.Contains(body, want) {
			t.Errorf("missing %q in %s", want, body)
		}
	}
	if strings.Contains(body, "last_closed_candle_age_seconds") {
		t.Error("the candle age is reported in generator mode only")
	}
}
