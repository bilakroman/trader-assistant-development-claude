package entrypoints

import (
	"net/http"
	"strings"
	"time"
)

// unmatchedRoute labels requests that match no route, so scanners cannot create unbounded label values.
const unmatchedRoute = "unmatched"

// RequestObserver receives one record per served HTTP request.
type RequestObserver interface {
	ObserveRequest(method, route string, status int, duration time.Duration)
}

// RequestMetricsMiddleware records method, route pattern, status and duration of every request.
type RequestMetricsMiddleware struct {
	observer RequestObserver
}

// NewRequestMetricsMiddleware creates the middleware.
func NewRequestMetricsMiddleware(observer RequestObserver) *RequestMetricsMiddleware {
	return &RequestMetricsMiddleware{observer: observer}
}

// Wrap decorates the router; it must wrap the mux directly, because the mux fills in the matched pattern.
func (m *RequestMetricsMiddleware) Wrap(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		recorder := &statusRecorder{ResponseWriter: w, status: http.StatusOK}
		started := time.Now()
		next.ServeHTTP(recorder, r)
		m.observer.ObserveRequest(r.Method, routeLabel(r.Pattern), recorder.status, time.Since(started))
	})
}

// routeLabel turns "GET /api/v1/candles" into "/api/v1/candles"; the catch-all pattern becomes "unmatched".
func routeLabel(pattern string) string {
	_, path, found := strings.Cut(pattern, " ")
	if !found {
		path = pattern
	}
	if path == "" || path == "/" {
		return unmatchedRoute
	}
	return path
}
