package entrypoints

import (
	"encoding/json"
	"errors"
	"net/http"
	"strings"

	"trader-assistant/market-data/application"
)

type candleList struct {
	Items []application.CandleSnapshot `json:"items"`
}

// CandlesHandler serves GET /api/v1/candles: it translates the request and delegates.
type CandlesHandler struct {
	history  *application.CandleHistory
	problems *ProblemWriter
}

// NewCandlesHandler creates the handler.
func NewCandlesHandler(history *application.CandleHistory, problems *ProblemWriter) *CandlesHandler {
	return &CandlesHandler{history: history, problems: problems}
}

// ServeHTTP implements http.Handler.
func (h *CandlesHandler) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	params := r.URL.Query()
	query, err := application.NewCandleQuery(application.RawCandleQuery{
		Instrument: params.Get("instrument"),
		Timeframe:  params.Get("timeframe"),
		From:       params.Get("from"),
		To:         params.Get("to"),
		Limit:      params.Get("limit"),
	})
	correlationID := CorrelationID(r.Context())
	if err != nil {
		var invalid *application.QueryValidationError
		if errors.As(err, &invalid) {
			h.problems.Write(w, http.StatusBadRequest, CodeValidationFailed, "Validation failed", strings.Join(invalid.Violations, "; "), correlationID)
			return
		}
		h.problems.Write(w, http.StatusInternalServerError, CodeInternalError, "Internal error", "", correlationID)
		return
	}
	candles, err := h.history.Find(r.Context(), query)
	if errors.Is(err, application.ErrStreamNotServed) {
		h.problems.Write(w, http.StatusNotFound, CodeNotFound, "Stream not found", "this instance does not serve "+query.Key().String(), correlationID)
		return
	}
	if err != nil {
		h.problems.Write(w, http.StatusInternalServerError, CodeInternalError, "Internal error", "", correlationID)
		return
	}
	list := candleList{Items: make([]application.CandleSnapshot, 0, len(candles))}
	for _, candle := range candles {
		list.Items = append(list.Items, application.NewCandleSnapshot(candle))
	}
	w.Header().Set("Content-Type", "application/json")
	// Headers are sent; a failed write only means the client went away.
	_ = json.NewEncoder(w).Encode(list)
}
