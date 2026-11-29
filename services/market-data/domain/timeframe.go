package domain

import (
	"strings"
	"time"
)

// BaseTimeframeDuration is the length of M1, the timeframe every other one is aggregated from.
const BaseTimeframeDuration = time.Minute

// Timeframe is the duration of a candle.
type Timeframe struct {
	code     string
	duration time.Duration
}

// timeframeDurations lists every timeframe of the contract enum (common.schema.json), finest first.
var timeframeDurations = []struct {
	code     string
	duration time.Duration
}{
	{"M1", BaseTimeframeDuration},
	{"M3", 3 * time.Minute},
	{"M5", 5 * time.Minute},
	{"M15", 15 * time.Minute},
	{"H1", time.Hour},
}

// NewTimeframe resolves a timeframe code (M1, M3, M5, M15 or H1).
func NewTimeframe(code string) (Timeframe, error) {
	for _, known := range timeframeDurations {
		if known.code == code {
			return Timeframe{code: known.code, duration: known.duration}, nil
		}
	}
	return Timeframe{}, NewValidationError("timeframe", "must be one of "+strings.Join(TimeframeCodes(), ", "))
}

// TimeframeCodes returns the code of every known timeframe, finest first.
func TimeframeCodes() []string {
	codes := make([]string, 0, len(timeframeDurations))
	for _, known := range timeframeDurations {
		codes = append(codes, known.code)
	}
	return codes
}

// Finer tells whether this timeframe is shorter than other.
func (t Timeframe) Finer(other Timeframe) bool {
	return t.duration < other.duration
}

// Duration returns the length of one candle.
func (t Timeframe) Duration() time.Duration {
	return t.duration
}

// String returns the timeframe code.
func (t Timeframe) String() string {
	return t.code
}

// IsBase tells whether this is M1.
func (t Timeframe) IsBase() bool {
	return t.duration == BaseTimeframeDuration
}

// Aligned tells whether instant is the start of a candle of this timeframe.
func (t Timeframe) Aligned(instant time.Time) bool {
	return instant.UTC().Equal(t.AlignDown(instant))
}

// AlignDown returns the start of the candle interval that contains instant.
func (t Timeframe) AlignDown(instant time.Time) time.Time {
	return instant.UTC().Truncate(t.duration)
}

// AlignUp returns the start of the first candle interval that begins at or after instant.
func (t Timeframe) AlignUp(instant time.Time) time.Time {
	aligned := t.AlignDown(instant)
	if aligned.Equal(instant.UTC()) {
		return aligned
	}
	return aligned.Add(t.duration)
}

// CandleCount returns how many M1 candles one candle of this timeframe consists of.
func (t Timeframe) CandleCount() int {
	return int(t.duration / BaseTimeframeDuration)
}
