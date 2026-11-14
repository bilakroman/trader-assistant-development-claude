package domain

import "time"

// Timeline maps a candle index to the synthetic open time of the candle.
type Timeline struct {
	start     time.Time
	timeframe Timeframe
}

// NewTimeline creates a timeline whose candle 0 opens at start.
func NewTimeline(start time.Time, timeframe Timeframe) (Timeline, error) {
	if start.IsZero() {
		return Timeline{}, NewValidationError("start", "is required")
	}
	return Timeline{start: start.UTC(), timeframe: timeframe}, nil
}

// OpenTime returns start + index * timeframe.
func (t Timeline) OpenTime(index uint64) time.Time {
	return t.start.Add(time.Duration(index) * t.timeframe.Duration())
}
