package adapters

import (
	"net/http"
	"strconv"
	"time"

	"github.com/prometheus/client_golang/prometheus"
	"github.com/prometheus/client_golang/prometheus/collectors"
	"github.com/prometheus/client_golang/prometheus/promhttp"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

// PrometheusMetrics owns the metric registry of the process: the runtime's default metrics, the HTTP metrics and
// the counters of docs/design.md. It never reaches for a global registry.
type PrometheusMetrics struct {
	registry        *prometheus.Registry
	published       *prometheus.CounterVec
	storeErrors     prometheus.Counter
	requests        *prometheus.CounterVec
	requestDuration *prometheus.HistogramVec
	clock           application.Clock
	lastClosed      lastClosedClock
}

// NewPrometheusMetrics registers every metric; the published counter starts at 0 for each served timeframe.
func NewPrometheusMetrics(clock application.Clock, timeframes []domain.Timeframe) (*PrometheusMetrics, error) {
	metrics := &PrometheusMetrics{
		registry: prometheus.NewRegistry(),
		clock:    clock,
		published: prometheus.NewCounterVec(prometheus.CounterOpts{
			Name: "candles_published_total", Help: "Candle versions published to market.candles.v1.",
		}, []string{"timeframe"}),
		storeErrors: prometheus.NewCounter(prometheus.CounterOpts{
			Name: "candle_store_errors_total", Help: "Failed candle store operations.",
		}),
		requests: prometheus.NewCounterVec(prometheus.CounterOpts{
			Name: "http_requests_total", Help: "HTTP requests served.",
		}, []string{"method", "route", "status"}),
		requestDuration: prometheus.NewHistogramVec(prometheus.HistogramOpts{
			Name: "http_request_duration_seconds", Help: "HTTP request duration.", Buckets: prometheus.DefBuckets,
		}, []string{"method", "route", "status"}),
	}
	metrics.lastClosed.set(clock.Now())
	age := prometheus.NewGaugeFunc(prometheus.GaugeOpts{
		Name: "last_closed_candle_age_seconds", Help: "Seconds since the last closed M1 candle was stored, or since start.",
	}, func() float64 { return clock.Now().Sub(metrics.lastClosed.get()).Seconds() })
	for _, collector := range []prometheus.Collector{
		collectors.NewGoCollector(), collectors.NewProcessCollector(collectors.ProcessCollectorOpts{}),
		metrics.published, metrics.storeErrors, metrics.requests, metrics.requestDuration, age,
	} {
		if err := metrics.registry.Register(collector); err != nil {
			return nil, err
		}
	}
	for _, timeframe := range timeframes {
		metrics.published.WithLabelValues(timeframe.String())
	}
	return metrics, nil
}

// CandlePublished counts one published version.
func (m *PrometheusMetrics) CandlePublished(timeframe domain.Timeframe) {
	m.published.WithLabelValues(timeframe.String()).Inc()
}

// StoreFailed counts one failed store operation.
func (m *PrometheusMetrics) StoreFailed() {
	m.storeErrors.Inc()
}

// BaseCandleClosed records that a closed M1 candle was stored just now.
func (m *PrometheusMetrics) BaseCandleClosed() {
	m.lastClosed.set(m.clock.Now())
}

// ObserveRequest records one HTTP request.
func (m *PrometheusMetrics) ObserveRequest(method, route string, status int, duration time.Duration) {
	labels := []string{method, route, strconv.Itoa(status)}
	m.requests.WithLabelValues(labels...).Inc()
	m.requestDuration.WithLabelValues(labels...).Observe(duration.Seconds())
}

// Handler serves the metrics in the Prometheus text format.
func (m *PrometheusMetrics) Handler() http.Handler {
	return promhttp.HandlerFor(m.registry, promhttp.HandlerOpts{})
}
