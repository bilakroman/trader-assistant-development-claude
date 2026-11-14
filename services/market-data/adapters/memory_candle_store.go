package adapters

import (
	"sync"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

type streamKey struct {
	instrument string
	timeframe  string
}

// candleRing is a bounded ring buffer; the oldest candle is dropped when full.
type candleRing struct {
	items []domain.Candle
	head  int
	size  int
}

func newCandleRing(capacity int) *candleRing {
	return &candleRing{items: make([]domain.Candle, capacity)}
}

func (r *candleRing) at(position int) domain.Candle {
	return r.items[(r.head+position)%len(r.items)]
}

func (r *candleRing) append(candle domain.Candle) {
	if r.size > 0 && r.at(r.size-1).OpenTime().Equal(candle.OpenTime()) {
		r.items[(r.head+r.size-1)%len(r.items)] = candle
		return
	}
	if r.size == len(r.items) {
		r.head = (r.head + 1) % len(r.items)
		r.size--
	}
	r.items[(r.head+r.size)%len(r.items)] = candle
	r.size++
}

// MemoryCandleStore keeps the latest version of the most recent candles in memory.
type MemoryCandleStore struct {
	mutex    sync.RWMutex
	capacity int
	rings    map[streamKey]*candleRing
}

// NewMemoryCandleStore creates a store holding at most capacity candles per stream.
func NewMemoryCandleStore(capacity int) (*MemoryCandleStore, error) {
	if capacity < 1 {
		return nil, domain.NewValidationError("capacity", "must be at least 1")
	}
	return &MemoryCandleStore{capacity: capacity, rings: make(map[streamKey]*candleRing)}, nil
}

// Append stores a version, replacing the stored one of the same candle.
func (s *MemoryCandleStore) Append(candle domain.Candle) {
	key := streamKey{candle.Instrument().String(), candle.Timeframe().String()}
	s.mutex.Lock()
	defer s.mutex.Unlock()
	ring, found := s.rings[key]
	if !found {
		ring = newCandleRing(s.capacity)
		s.rings[key] = ring
	}
	ring.append(candle)
}

// Query returns the most recent matching candles, oldest first.
func (s *MemoryCandleStore) Query(query application.CandleQuery) []domain.Candle {
	key := streamKey{query.Instrument().String(), query.Timeframe().String()}
	s.mutex.RLock()
	defer s.mutex.RUnlock()
	ring, found := s.rings[key]
	if !found {
		return []domain.Candle{}
	}
	matches := make([]domain.Candle, 0, min(ring.size, query.Limit()))
	for position := 0; position < ring.size; position++ {
		if candle := ring.at(position); query.Contains(candle.OpenTime()) {
			matches = append(matches, candle)
		}
	}
	if len(matches) > query.Limit() {
		matches = matches[len(matches)-query.Limit():]
	}
	return matches
}
