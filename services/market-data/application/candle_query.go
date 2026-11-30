package application

import (
	"fmt"
	"strconv"
	"strings"
	"time"

	"trader-assistant/market-data/domain"
)

const (
	// DefaultLimit is used when the request names no limit.
	DefaultLimit = 300
	// MaxLimit is the largest accepted limit.
	MaxLimit = 1000
)

// RawCandleQuery carries the request parameters as received; empty means absent.
type RawCandleQuery struct {
	Instrument string
	Timeframe  string
	From       string
	To         string
	Limit      string
}

// QueryValidationError lists every violation of a candle query.
type QueryValidationError struct {
	Violations []string
}

// Error implements error.
func (e *QueryValidationError) Error() string {
	return "invalid query: " + strings.Join(e.Violations, "; ")
}

// CandleQuery is a validated history request: half-open range [from, to), most recent `limit` candles.
type CandleQuery struct {
	instrument domain.Instrument
	timeframe  domain.Timeframe
	from       *time.Time
	to         *time.Time
	limit      int
}

// NewCandleQuery validates the raw parameters and reports all violations at once.
func NewCandleQuery(raw RawCandleQuery) (CandleQuery, error) {
	var violations []string
	query := CandleQuery{limit: DefaultLimit}
	var err error
	if query.instrument, err = domain.NewInstrument(raw.Instrument); err != nil {
		violations = append(violations, "instrument: required, must match ^[A-Z0-9]{3,12}$")
	}
	if query.timeframe, err = domain.NewTimeframe(raw.Timeframe); err != nil {
		violations = append(violations, "timeframe: required, must be one of "+strings.Join(domain.TimeframeCodes(), ", "))
	}
	var violation string
	if query.from, violation = parseBound("from", raw.From); violation != "" {
		violations = append(violations, violation)
	}
	if query.to, violation = parseBound("to", raw.To); violation != "" {
		violations = append(violations, violation)
	}
	if raw.Limit != "" {
		limit, convErr := strconv.Atoi(raw.Limit)
		if convErr != nil || limit < 1 || limit > MaxLimit {
			violations = append(violations, fmt.Sprintf("limit: must be an integer within 1..%d", MaxLimit))
		} else {
			query.limit = limit
		}
	}
	if len(violations) > 0 {
		return CandleQuery{}, &QueryValidationError{Violations: violations}
	}
	return query, nil
}

// NewCandleRangeQuery asks for the candles of one stream in [from, to), the most recent `limit` of them.
func NewCandleRangeQuery(key domain.StreamKey, from, to time.Time, limit int) (CandleQuery, error) {
	if limit < 1 || limit > MaxLimit {
		return CandleQuery{}, &QueryValidationError{Violations: []string{fmt.Sprintf("limit: must be an integer within 1..%d", MaxLimit)}}
	}
	return CandleQuery{instrument: key.Instrument(), timeframe: key.Timeframe(), from: &from, to: &to, limit: limit}, nil
}

func parseBound(name, value string) (*time.Time, string) {
	if value == "" {
		return nil, ""
	}
	parsed, err := time.Parse(time.RFC3339, value)
	if err != nil || !strings.HasSuffix(value, "Z") {
		return nil, name + ": must be an RFC 3339 UTC timestamp ending with Z"
	}
	return &parsed, ""
}

// Instrument returns the requested instrument.
func (q CandleQuery) Instrument() domain.Instrument { return q.instrument }

// Timeframe returns the requested timeframe.
func (q CandleQuery) Timeframe() domain.Timeframe { return q.timeframe }

// Limit returns the maximum number of candles.
func (q CandleQuery) Limit() int { return q.limit }

// Key returns the stream the query asks for.
func (q CandleQuery) Key() domain.StreamKey { return domain.NewStreamKey(q.instrument, q.timeframe) }

// From returns the inclusive lower bound, if any.
func (q CandleQuery) From() (time.Time, bool) { return boundValue(q.from) }

// To returns the exclusive upper bound, if any.
func (q CandleQuery) To() (time.Time, bool) { return boundValue(q.to) }

func boundValue(bound *time.Time) (time.Time, bool) {
	if bound == nil {
		return time.Time{}, false
	}
	return *bound, true
}

// Contains tells whether an open time lies in [from, to).
func (q CandleQuery) Contains(openTime time.Time) bool {
	if q.from != nil && openTime.Before(*q.from) {
		return false
	}
	return q.to == nil || openTime.Before(*q.to)
}
