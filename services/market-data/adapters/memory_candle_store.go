package adapters

import (
	"context"
	"sort"
	"sync"
	"time"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

// MemoryCandleStore keeps the latest version of every candle in memory. It follows the same rules as the
// PostgreSQL store and serves the unit tests of the layers above it.
type MemoryCandleStore struct {
	mutex     sync.RWMutex
	streams   map[domain.StreamKey]map[time.Time]domain.Candle
	sequences map[domain.StreamKey]uint64
}

// NewMemoryCandleStore creates an empty store.
func NewMemoryCandleStore() *MemoryCandleStore {
	return &MemoryCandleStore{streams: make(map[domain.StreamKey]map[time.Time]domain.Candle), sequences: make(map[domain.StreamKey]uint64)}
}

// Save stores a version unless a higher sequence is already stored for the same candle.
func (s *MemoryCandleStore) Save(_ context.Context, candle domain.Candle) error {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	s.put(candle)
	return nil
}

// SaveAll stores every version.
func (s *MemoryCandleStore) SaveAll(_ context.Context, candles []domain.Candle) error {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	for _, candle := range candles {
		s.put(candle)
	}
	return nil
}

func (s *MemoryCandleStore) put(candle domain.Candle) {
	key := domain.NewStreamKey(candle.Instrument(), candle.Timeframe())
	s.sequences[key] = max(s.sequences[key], candle.Sequence())
	candles, found := s.streams[key]
	if !found {
		candles = make(map[time.Time]domain.Candle)
		s.streams[key] = candles
	}
	if stored, exists := candles[candle.OpenTime()]; exists && stored.Sequence() >= candle.Sequence() {
		return
	}
	candles[candle.OpenTime()] = candle
}

// Query returns the most recent matching candles, oldest first.
func (s *MemoryCandleStore) Query(_ context.Context, query application.CandleQuery) ([]domain.Candle, error) {
	s.mutex.RLock()
	defer s.mutex.RUnlock()
	matches := make([]domain.Candle, 0)
	for _, candle := range s.streams[query.Key()] {
		if query.Contains(candle.OpenTime()) {
			matches = append(matches, candle)
		}
	}
	sort.Slice(matches, func(a, b int) bool { return matches[a].OpenTime().Before(matches[b].OpenTime()) })
	if len(matches) > query.Limit() {
		matches = matches[len(matches)-query.Limit():]
	}
	return matches, nil
}

// Following returns the oldest candles of the stream that open at or after from.
func (s *MemoryCandleStore) Following(_ context.Context, key domain.StreamKey, from time.Time, limit int) ([]domain.Candle, error) {
	s.mutex.RLock()
	defer s.mutex.RUnlock()
	matches := make([]domain.Candle, 0)
	for _, candle := range s.streams[key] {
		if !candle.OpenTime().Before(from) {
			matches = append(matches, candle)
		}
	}
	sort.Slice(matches, func(a, b int) bool { return matches[a].OpenTime().Before(matches[b].OpenTime()) })
	return matches[:min(len(matches), limit)], nil
}

// EraseInstrument deletes the candles of the instrument; the sequences stay.
func (s *MemoryCandleStore) EraseInstrument(_ context.Context, instrument domain.Instrument) error {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	for key := range s.streams {
		if key.Instrument() == instrument {
			delete(s.streams, key)
		}
	}
	return nil
}

// MaxSequence returns the highest sequence ever stored in the stream.
func (s *MemoryCandleStore) MaxSequence(_ context.Context, key domain.StreamKey) (uint64, error) {
	s.mutex.RLock()
	defer s.mutex.RUnlock()
	return s.sequences[key], nil
}

// LatestClosedOpenTime returns the open time of the newest closed candle of the stream.
func (s *MemoryCandleStore) LatestClosedOpenTime(_ context.Context, key domain.StreamKey) (time.Time, bool, error) {
	s.mutex.RLock()
	defer s.mutex.RUnlock()
	var latest time.Time
	found := false
	for _, candle := range s.streams[key] {
		if candle.IsClosed() && (!found || candle.OpenTime().After(latest)) {
			latest, found = candle.OpenTime(), true
		}
	}
	return latest, found, nil
}

// Ping always succeeds.
func (*MemoryCandleStore) Ping(context.Context) error { return nil }
