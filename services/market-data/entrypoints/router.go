package entrypoints

import "net/http"

// NewRouter maps the routes of the OpenAPI document; anything else is a NOT_FOUND problem.
func NewRouter(candles *CandlesHandler, source *SourceHandler, replay *ReplayControlHandler, imported *ImportedCandlesHandler, health *HealthHandler,
	metrics http.Handler, problems *ProblemWriter, correlation *CorrelationMiddleware, requests *RequestMetricsMiddleware) http.Handler {
	mux := http.NewServeMux()
	mux.Handle("GET /api/v1/candles", candles)
	mux.Handle("GET /api/v1/source", source)
	mux.HandleFunc("POST /api/v1/source/pause", replay.Pause)
	mux.HandleFunc("POST /api/v1/source/resume", replay.Resume)
	mux.Handle("GET /internal/v1/imported-candles", imported)
	mux.Handle("GET /metrics", metrics)
	mux.HandleFunc("GET /health/live", health.Live)
	mux.HandleFunc("GET /health/ready", health.Ready)
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		problems.Write(w, http.StatusNotFound, CodeNotFound, "Not found", "", CorrelationID(r.Context()))
	})
	return correlation.Wrap(requests.Wrap(mux))
}
