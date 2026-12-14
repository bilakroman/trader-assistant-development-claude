package application

import (
	"sync"
	"time"

	"trader-assistant/market-data/domain"
)

const (
	stateRunning  = "running"
	statePaused   = "paused"
	stateFinished = "finished"
)

// SourceSnapshot is the wire shape of GET /api/v1/source (contracts/schemas/market-source.schema.json).
type SourceSnapshot struct {
	Mode          string `json:"mode"`
	Source        string `json:"source"`
	Instrument    string `json:"instrument"`
	State         string `json:"state"`
	CursorTime    string `json:"cursor_time,omitempty"`
	DataFirstTime string `json:"data_first_time,omitempty"`
	DataLastTime  string `json:"data_last_time,omitempty"`
}

// SourceStatus is the state of the market data source, answered from memory (rule 8 of the replay): the mode, the
// replay cursor and the bounds of the imported data. Only a replay has a cursor, can be paused and can finish.
type SourceStatus struct {
	mutex      sync.RWMutex
	mode       domain.MarketMode
	instrument domain.Instrument
	paused     bool
	finished   bool
	cursor     time.Time
	first      time.Time
	last       time.Time
}

// NewSourceStatus creates the state of a source that is running and has no cursor yet.
func NewSourceStatus(mode domain.MarketMode, instrument domain.Instrument) *SourceStatus {
	return &SourceStatus{mode: mode, instrument: instrument}
}

// DataBounds records the open times of the first and the last imported candle of the instrument.
func (s *SourceStatus) DataBounds(first, last time.Time) {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	s.first, s.last = first.UTC(), last.UTC()
}

// Advance records the open time of the last published M1 candle of a replay.
func (s *SourceStatus) Advance(cursor time.Time) {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	s.cursor = cursor.UTC()
}

// Pause records that nothing more is published until a resume.
func (s *SourceStatus) Pause() {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	s.paused = true
}

// Resume records that the publication goes on.
func (s *SourceStatus) Resume() {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	s.paused = false
}

// Finished tells whether a replay published its last candle.
func (s *SourceStatus) Finished() bool {
	s.mutex.RLock()
	defer s.mutex.RUnlock()
	return s.finished
}

// Finish records that a replay published its last candle and closed the pending aggregates.
func (s *SourceStatus) Finish() {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	s.finished = true
}

// Rewind clears the cursor and the finished state: a replay starts from its configured start.
func (s *SourceStatus) Rewind() {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	s.finished = false
	s.paused = false
	s.cursor = time.Time{}
}

// Snapshot returns the state in its wire shape; a generator reports neither a cursor nor data bounds.
func (s *SourceStatus) Snapshot() SourceSnapshot {
	s.mutex.RLock()
	defer s.mutex.RUnlock()
	snapshot := SourceSnapshot{
		Mode:       s.mode.String(),
		Source:     string(s.mode.Source()),
		Instrument: s.instrument.String(),
		State:      stateRunning,
	}
	if !s.mode.IsReplay() {
		return snapshot
	}
	switch {
	case s.finished:
		snapshot.State = stateFinished
	case s.paused:
		snapshot.State = statePaused
	}
	snapshot.CursorTime = formatOptionalTime(s.cursor)
	snapshot.DataFirstTime = formatOptionalTime(s.first)
	snapshot.DataLastTime = formatOptionalTime(s.last)
	return snapshot
}

// EndsWithData tells whether the source can run out of data: a replay does, a generator never.
func (s *SourceStatus) EndsWithData() bool {
	return s.mode.IsReplay()
}

func formatOptionalTime(instant time.Time) string {
	if instant.IsZero() {
		return ""
	}
	return instant.Format(OpenTimeLayout)
}
