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
	t.Helper()
	m5, _ := domain.NewTimeframe("M5")
	metrics, err := NewPrometheusMetrics(clock, []domain.Timeframe{m5})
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

	metrics.BaseCandleClosed()
	clock.now = time.Unix(1032, 0)

	if body := scrape(t, metrics); !strings.Contains(body, "last_closed_candle_age_seconds 2") {
		t.Errorf("age since close: %s", body)
	}
}
