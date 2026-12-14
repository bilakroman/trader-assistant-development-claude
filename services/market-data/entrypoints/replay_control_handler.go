package entrypoints

import (
	"encoding/json"
	"errors"
	"net/http"

	"trader-assistant/market-data/application"
)

// ReplayControlHandler serves POST /api/v1/source/pause and /resume: it translates and delegates.
type ReplayControlHandler struct {
	control  *application.ReplayControl
	problems *ProblemWriter
}

// NewReplayControlHandler creates the handler.
func NewReplayControlHandler(control *application.ReplayControl, problems *ProblemWriter) *ReplayControlHandler {
	return &ReplayControlHandler{control: control, problems: problems}
}

// Pause answers the source state once nothing more is published.
func (h *ReplayControlHandler) Pause(w http.ResponseWriter, r *http.Request) {
	snapshot, err := h.control.Pause(CorrelationID(r.Context()))
	h.answer(w, r, snapshot, err)
}

// Resume answers the source state of the replay that goes on.
func (h *ReplayControlHandler) Resume(w http.ResponseWriter, r *http.Request) {
	snapshot, err := h.control.Resume(CorrelationID(r.Context()))
	h.answer(w, r, snapshot, err)
}

func (h *ReplayControlHandler) answer(w http.ResponseWriter, r *http.Request, snapshot application.SourceSnapshot, err error) {
	correlationID := CorrelationID(r.Context())
	switch {
	case errors.Is(err, application.ErrNotReplay), errors.Is(err, application.ErrReplayFinished):
		h.problems.Write(w, http.StatusConflict, CodeConflict, "Conflict", err.Error(), correlationID)
	case err != nil:
		h.problems.Write(w, http.StatusInternalServerError, CodeInternalError, "Internal error", "", correlationID)
	default:
		w.Header().Set("Content-Type", "application/json")
		// Headers are sent; a failed write only means the client went away.
		_ = json.NewEncoder(w).Encode(snapshot)
	}
}
