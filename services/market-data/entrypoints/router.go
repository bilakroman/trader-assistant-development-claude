package entrypoints

import "net/http"

// NewRouter maps the routes of the OpenAPI document; anything else is a NOT_FOUND problem.
func NewRouter(candles *CandlesHandler, health *HealthHandler, problems *ProblemWriter, middleware *CorrelationMiddleware) http.Handler {
	mux := http.NewServeMux()
	mux.Handle("GET /api/v1/candles", candles)
	mux.HandleFunc("GET /health/live", health.Live)
	mux.HandleFunc("GET /health/ready", health.Ready)
	mux.HandleFunc("/", func(w http.ResponseWriter, r *http.Request) {
		problems.Write(w, http.StatusNotFound, CodeNotFound, "Not found", "", CorrelationID(r.Context()))
	})
	return middleware.Wrap(mux)
}
