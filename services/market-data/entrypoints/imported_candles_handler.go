package entrypoints

import (
	"encoding/json"
	"errors"
	"net/http"
	"strings"

	"trader-assistant/market-data/application"
)

// ImportedCandlesHandler serves GET /internal/v1/imported-candles: it translates the request and delegates.
type ImportedCandlesHandler struct {
	history  *application.ImportedCandleHistory
	problems *ProblemWriter
}

// NewImportedCandlesHandler creates the handler.
func NewImportedCandlesHandler(history *application.ImportedCandleHistory, problems *ProblemWriter) *ImportedCandlesHandler {
	return &ImportedCandlesHandler{history: history, problems: problems}
}

// ServeHTTP implements http.Handler.
func (h *ImportedCandlesHandler) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	correlationID := CorrelationID(r.Context())
	params := r.URL.Query()
	query, err := application.NewImportedCandleQuery(application.RawImportedCandleQuery{
		Instrument: params.Get("instrument"),
		Timeframe:  params.Get("timeframe"),
		From:       params.Get("from"),
		To:         params.Get("to"),
		Limit:      params.Get("limit"),
	})
	if err != nil {
		h.writeQueryError(w, err, correlationID)
		return
	}
	candles, err := h.history.Find(r.Context(), query)
	switch {
	case errors.Is(err, application.ErrImportedDataUnavailable):
		h.problems.Write(w, http.StatusNotFound, CodeNotFound, "Not found", "imported candles are available in replay mode only", correlationID)
		return
	case errors.Is(err, application.ErrNoImportedData):
		h.problems.Write(w, http.StatusNotFound, CodeNotFound, "Instrument not found", "no imported candles for "+query.Instrument().String(), correlationID)
		return
	case err != nil:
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

func (h *ImportedCandlesHandler) writeQueryError(w http.ResponseWriter, err error, correlationID string) {
	var invalid *application.QueryValidationError
	if errors.As(err, &invalid) {
		h.problems.Write(w, http.StatusBadRequest, CodeValidationFailed, "Validation failed", strings.Join(invalid.Violations, "; "), correlationID)
		return
	}
	h.problems.Write(w, http.StatusInternalServerError, CodeInternalError, "Internal error", "", correlationID)
}
