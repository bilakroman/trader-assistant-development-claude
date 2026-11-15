package application

import (
	"errors"
	"testing"
	"time"
)

func validRaw() RawCandleQuery {
	return RawCandleQuery{Instrument: "EURUSD", Timeframe: "M1"}
}

func TestNewCandleQueryDefaults(t *testing.T) {
	query, err := NewCandleQuery(validRaw())
	if err != nil {
		t.Fatal(err)
	}
	if query.Limit() != DefaultLimit || query.Instrument().String() != "EURUSD" || query.Timeframe().String() != "M1" {
		t.Errorf("unexpected query %+v", query)
	}
	if !query.Contains(time.Unix(0, 0)) || !query.Contains(time.Date(2100, 1, 1, 0, 0, 0, 0, time.UTC)) {
		t.Error("an open range contains everything")
	}
}

func TestNewCandleQueryRange(t *testing.T) {
	raw := validRaw()
	raw.From, raw.To, raw.Limit = "2026-01-05T00:10:00Z", "2026-01-05T00:20:00Z", "1000"
	query, err := NewCandleQuery(raw)
	if err != nil || query.Limit() != 1000 {
		t.Fatal(err, query.Limit())
	}
	at := func(minute int) time.Time { return time.Date(2026, 1, 5, 0, minute, 0, 0, time.UTC) }
	if query.Contains(at(9)) || !query.Contains(at(10)) || !query.Contains(at(19)) || query.Contains(at(20)) {
		t.Error("range must be half-open: from <= open_time < to")
	}
}

func TestNewCandleQueryViolations(t *testing.T) {
	cases := map[string]func(*RawCandleQuery){
		"missing instrument": func(r *RawCandleQuery) { r.Instrument = "" },
		"lowercase":          func(r *RawCandleQuery) { r.Instrument = "eurusd" },
		"missing timeframe":  func(r *RawCandleQuery) { r.Timeframe = "" },
		"unknown timeframe":  func(r *RawCandleQuery) { r.Timeframe = "H1" },
		"bad from":           func(r *RawCandleQuery) { r.From = "yesterday" },
		"offset to":          func(r *RawCandleQuery) { r.To = "2026-01-05T00:00:00+01:00" },
		"limit zero":         func(r *RawCandleQuery) { r.Limit = "0" },
		"limit too large":    func(r *RawCandleQuery) { r.Limit = "1001" },
		"limit text":         func(r *RawCandleQuery) { r.Limit = "ten" },
	}
	for name, mutate := range cases {
		raw := validRaw()
		mutate(&raw)
		_, err := NewCandleQuery(raw)
		var invalid *QueryValidationError
		if !errors.As(err, &invalid) || len(invalid.Violations) != 1 || invalid.Error() == "" {
			t.Errorf("%s: got %v", name, err)
		}
	}
}

func TestNewCandleQueryReportsAllViolations(t *testing.T) {
	_, err := NewCandleQuery(RawCandleQuery{})
	var invalid *QueryValidationError
	if !errors.As(err, &invalid) || len(invalid.Violations) != 2 {
		t.Errorf("got %v", err)
	}
}
