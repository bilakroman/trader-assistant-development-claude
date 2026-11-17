package entrypoints

import (
	"context"
	"log/slog"
	"net/http"
	"regexp"
	"strings"
	"time"
)

// CorrelationHeader carries the correlation id.
const CorrelationHeader = "X-Correlation-Id"

// Probe and scrape requests arrive every few seconds and are logged at debug only.
const (
	healthPathPrefix = "/health/"
	metricsPath      = "/metrics"
)

type correlationKey struct{}

var uuidPattern = regexp.MustCompile(`^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$`)

// IDGenerator creates correlation ids.
type IDGenerator interface {
	NewID() string
}

// CorrelationMiddleware propagates or generates the correlation id, returns it in the response and logs each request.
type CorrelationMiddleware struct {
	ids    IDGenerator
	logger *slog.Logger
}

// NewCorrelationMiddleware creates the middleware.
func NewCorrelationMiddleware(ids IDGenerator, logger *slog.Logger) *CorrelationMiddleware {
	return &CorrelationMiddleware{ids: ids, logger: logger}
}

// Wrap decorates next.
func (m *CorrelationMiddleware) Wrap(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		correlationID := r.Header.Get(CorrelationHeader)
		if !uuidPattern.MatchString(correlationID) {
			correlationID = m.ids.NewID()
		}
		w.Header().Set(CorrelationHeader, correlationID)
		recorder := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
		started := time.Now()
		next.ServeHTTP(recorder, r.WithContext(context.WithValue(r.Context(), correlationKey{}, correlationID)))
		level := slog.LevelInfo
		if strings.HasPrefix(r.URL.Path, healthPathPrefix) || r.URL.Path == metricsPath {
			level = slog.LevelDebug
		}
		m.logger.Log(r.Context(), level, "request", "correlation_id", correlationID, "method", r.Method, "path", r.URL.Path,
			"status", recorder.status, "duration_ms", time.Since(started).Milliseconds())
	})
}

// CorrelationID returns the id stored in ctx by the middleware.
func CorrelationID(ctx context.Context) string {
	id, _ := ctx.Value(correlationKey{}).(string)
	return id
}

type statusRecorder struct {
	http.ResponseWriter
	status int
}

func (s *statusRecorder) WriteHeader(status int) {
	s.status = status
	s.ResponseWriter.WriteHeader(status)
}
