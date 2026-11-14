package domain

import "time"

// Timeframe is the duration of a candle.
type Timeframe struct {
	code     string
	duration time.Duration
}

// NewTimeframe resolves a timeframe code (M1, M5 or M15).
func NewTimeframe(code string) (Timeframe, error) {
	switch code {
	case "M1":
		return Timeframe{code: code, duration: time.Minute}, nil
	case "M5":
		return Timeframe{code: code, duration: 5 * time.Minute}, nil
	case "M15":
		return Timeframe{code: code, duration: 15 * time.Minute}, nil
	default:
		return Timeframe{}, NewValidationError("timeframe", "must be one of M1, M5, M15")
	}
}

// Duration returns the length of one candle.
func (t Timeframe) Duration() time.Duration {
	return t.duration
}

// String returns the timeframe code.
func (t Timeframe) String() string {
	return t.code
}
