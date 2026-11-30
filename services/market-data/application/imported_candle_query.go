package application

import (
	"fmt"
	"strconv"
	"strings"
	"time"

	"trader-assistant/market-data/domain"
)

const (
	// DefaultImportedLimit is used when the request names no limit.
	DefaultImportedLimit = 1000
	// MaxImportedLimit is the largest accepted limit of GET /internal/v1/imported-candles.
	MaxImportedLimit = 5000
)

// RawImportedCandleQuery carries the request parameters as received; empty means absent.
type RawImportedCandleQuery struct {
	Instrument string
	Timeframe  string
	From       string
	To         string
	Limit      string
}

// ImportedCandleQuery is a validated request of imported candles: the oldest `limit` candles of [from, to).
type ImportedCandleQuery struct {
	instrument domain.Instrument
	timeframe  domain.Timeframe
	from       time.Time
	to         time.Time
	limit      int
}

// NewImportedCandleQuery validates the raw parameters and reports all violations at once; from and to are required.
func NewImportedCandleQuery(raw RawImportedCandleQuery) (ImportedCandleQuery, error) {
	var violations []string
	query := ImportedCandleQuery{limit: DefaultImportedLimit}
	var err error
	if query.instrument, err = domain.NewInstrument(raw.Instrument); err != nil {
		violations = append(violations, "instrument: required, must match ^[A-Z0-9]{3,12}$")
	}
	if query.timeframe, err = domain.NewTimeframe(raw.Timeframe); err != nil {
		violations = append(violations, "timeframe: required, must be one of "+strings.Join(domain.TimeframeCodes(), ", "))
	}
	for _, bound := range []struct {
		name  string
		value string
		into  *time.Time
	}{{"from", raw.From, &query.from}, {"to", raw.To, &query.to}} {
		parsed, violation := parseBound(bound.name, bound.value)
		if parsed == nil && violation == "" {
			violation = bound.name + ": required"
		}
		if violation != "" {
			violations = append(violations, violation)
			continue
		}
		*bound.into = parsed.UTC()
	}
	if raw.Limit != "" {
		limit, convErr := strconv.Atoi(raw.Limit)
		if convErr != nil || limit < 1 || limit > MaxImportedLimit {
			violations = append(violations, fmt.Sprintf("limit: must be an integer within 1..%d", MaxImportedLimit))
		} else {
			query.limit = limit
		}
	}
	if len(violations) > 0 {
		return ImportedCandleQuery{}, &QueryValidationError{Violations: violations}
	}
	return query, nil
}

// Instrument returns the requested instrument.
func (q ImportedCandleQuery) Instrument() domain.Instrument { return q.instrument }

// Timeframe returns the requested timeframe.
func (q ImportedCandleQuery) Timeframe() domain.Timeframe { return q.timeframe }

// From returns the inclusive lower bound.
func (q ImportedCandleQuery) From() time.Time { return q.from }

// To returns the exclusive upper bound.
func (q ImportedCandleQuery) To() time.Time { return q.to }

// Limit returns the maximum number of candles.
func (q ImportedCandleQuery) Limit() int { return q.limit }
