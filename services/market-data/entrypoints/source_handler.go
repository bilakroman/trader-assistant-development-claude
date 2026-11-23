package entrypoints

import (
	"encoding/json"
	"net/http"

	"trader-assistant/market-data/application"
)

// SourceHandler serves GET /api/v1/source from the in-memory source state.
type SourceHandler struct {
	status *application.SourceStatus
}

// NewSourceHandler creates the handler.
func NewSourceHandler(status *application.SourceStatus) *SourceHandler {
	return &SourceHandler{status: status}
}

// ServeHTTP implements http.Handler.
func (h *SourceHandler) ServeHTTP(w http.ResponseWriter, _ *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	// Headers are sent; a failed write only means the client went away.
	_ = json.NewEncoder(w).Encode(h.status.Snapshot())
}
