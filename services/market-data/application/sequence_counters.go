package application

import "trader-assistant/market-data/domain"

// SequenceCounters hands out the version number of each stream: strictly increasing, continuing from the
// highest stored value after a restart (rule 2 of streams.md). It is used by one goroutine only.
type SequenceCounters struct {
	last map[domain.StreamKey]uint64
}

// NewSequenceCounters creates counters that all start at 0.
func NewSequenceCounters() *SequenceCounters {
	return &SequenceCounters{last: make(map[domain.StreamKey]uint64)}
}

// Restore continues a stream after the highest sequence already stored.
func (c *SequenceCounters) Restore(key domain.StreamKey, highest uint64) {
	c.last[key] = highest
}

// Next returns the next version number of the stream, starting at 1.
func (c *SequenceCounters) Next(key domain.StreamKey) uint64 {
	c.last[key]++
	return c.last[key]
}
