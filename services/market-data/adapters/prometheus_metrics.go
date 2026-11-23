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
	replayCursor    prometheus.Gauge
	replayPublished prometheus.Counter
	replayFinished  prometheus.Gauge
	replay          bool
}

// NewPrometheusMetrics registers every metric; the published counter starts at 0 for each served timeframe. The
// mode decides the mode-specific ones: the age of the last closed candle is reported in generator mode only, the
// replay metrics in replay mode only.
func NewPrometheusMetrics(clock application.Clock, timeframes []domain.Timeframe, mode domain.MarketMode) (*PrometheusMetrics, error) {
	metrics := &PrometheusMetrics{
		registry: prometheus.NewRegistry(),
		clock:    clock,
		replay:   mode.IsReplay(),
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
	base := []prometheus.Collector{
		collectors.NewGoCollector(), collectors.NewProcessCollector(collectors.ProcessCollectorOpts{}),
		metrics.published, metrics.storeErrors, metrics.requests, metrics.requestDuration,
	}
	if metrics.replay {
		base = append(base, metrics.replayCollectors()...)
	} else {
		base = append(base, metrics.generatorCollectors(clock)...)
	}
	for _, collector := range base {
		if err := metrics.registry.Register(collector); err != nil {
			return nil, err
		}
	}
	for _, timeframe := range timeframes {
		metrics.published.WithLabelValues(timeframe.String())
	}
	return metrics, nil
}

func (m *PrometheusMetrics) generatorCollectors(clock application.Clock) []prometheus.Collector {
	m.lastClosed.set(clock.Now())
	return []prometheus.Collector{prometheus.NewGaugeFunc(prometheus.GaugeOpts{
		Name: "last_closed_candle_age_seconds", Help: "Seconds since the last closed M1 candle was stored, or since start.",
	}, func() float64 { return clock.Now().Sub(m.lastClosed.get()).Seconds() })}
}

func (m *PrometheusMetrics) replayCollectors() []prometheus.Collector {
	m.replayCursor = prometheus.NewGauge(prometheus.GaugeOpts{
		Name: "replay_cursor_timestamp_seconds", Help: "Open time of the last published M1 candle of the replay, Unix seconds; 0 before the first.",
	})
	m.replayPublished = prometheus.NewCounter(prometheus.CounterOpts{
		Name: "replay_candles_published_total", Help: "M1 candles published by the replay.",
	})
	m.replayFinished = prometheus.NewGauge(prometheus.GaugeOpts{
		Name: "replay_finished", Help: "1 once the replay published its last candle and closed the pending aggregates, else 0.",
	})
	return []prometheus.Collector{m.replayCursor, m.replayPublished, m.replayFinished}
}

// CandlePublished counts one published version.
func (m *PrometheusMetrics) CandlePublished(timeframe domain.Timeframe) {
	m.published.WithLabelValues(timeframe.String()).Inc()
}

// StoreFailed counts one failed store operation.
func (m *PrometheusMetrics) StoreFailed() {
	m.storeErrors.Inc()
}

// BaseCandleClosed records that a closed M1 candle was stored just now; in replay mode it moves the cursor.
func (m *PrometheusMetrics) BaseCandleClosed(openTime time.Time) {
	m.lastClosed.set(m.clock.Now())
	if m.replay {
		m.replayCursor.Set(float64(openTime.Unix()))
		m.replayPublished.Inc()
	}
}

// DataFinished records that the replay ended.
func (m *PrometheusMetrics) DataFinished() {
	if m.replay {
		m.replayFinished.Set(1)
	}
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
