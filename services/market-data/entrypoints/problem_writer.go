package entrypoints

import (
	"encoding/json"
	"net/http"
)

// Problem codes of contracts/schemas/error.schema.json.
const (
	CodeValidationFailed = "VALIDATION_FAILED"
	CodeNotFound         = "NOT_FOUND"
	CodeConflict         = "CONFLICT"
	CodeInternalError    = "INTERNAL_ERROR"

	problemContentType = "application/problem+json"
	problemTypeBase    = "/problems/"
)

type problem struct {
	Type          string `json:"type"`
	Title         string `json:"title"`
	Status        int    `json:"status"`
	Detail        string `json:"detail,omitempty"`
	Code          string `json:"code"`
	Retryable     bool   `json:"retryable"`
	CorrelationID string `json:"correlation_id"`
}

// ProblemWriter writes RFC 9457 error responses.
type ProblemWriter struct{}

// NewProblemWriter creates the writer.
func NewProblemWriter() *ProblemWriter { return &ProblemWriter{} }

// Write sends a problem+json response.
func (*ProblemWriter) Write(w http.ResponseWriter, status int, code, title, detail, correlationID string) {
	w.Header().Set("Content-Type", problemContentType)
	w.WriteHeader(status)
	// The status line is already sent; a failed write only means the client went away.
	_ = json.NewEncoder(w).Encode(problem{
		Type:          problemTypeBase + code,
		Title:         title,
		Status:        status,
		Detail:        detail,
		Code:          code,
		Retryable:     status >= http.StatusInternalServerError,
		CorrelationID: correlationID,
	})
}
