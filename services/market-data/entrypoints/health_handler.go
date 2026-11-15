package entrypoints

import (
	"encoding/json"
	"net/http"

	"trader-assistant/market-data/application"
)

type healthBody struct {
	Status string            `json:"status"`
	Checks map[string]string `json:"checks,omitempty"`
}

// HealthHandler serves /health/live and /health/ready.
type HealthHandler struct {
	readiness *application.Readiness
}

// NewHealthHandler creates the handler.
func NewHealthHandler(readiness *application.Readiness) *HealthHandler {
	return &HealthHandler{readiness: readiness}
}

// Live answers 200 while the process runs.
func (*HealthHandler) Live(w http.ResponseWriter, _ *http.Request) {
	h := healthBody{Status: application.StateOK}
	writeHealth(w, http.StatusOK, h)
}

// Ready answers 200 when ready, 503 otherwise.
func (h *HealthHandler) Ready(w http.ResponseWriter, r *http.Request) {
	report := h.readiness.Check(r.Context())
	status := http.StatusOK
	if !report.Ready() {
		status = http.StatusServiceUnavailable
	}
	writeHealth(w, status, healthBody{Status: report.Status(), Checks: report.Checks()})
}

func writeHealth(w http.ResponseWriter, status int, body healthBody) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	// The status line is already sent; a failed write only means the client went away.
	_ = json.NewEncoder(w).Encode(body)
}
