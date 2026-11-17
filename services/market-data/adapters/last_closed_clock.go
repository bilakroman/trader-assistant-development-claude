package adapters

import (
	"sync"
	"time"
)

// lastClosedClock holds the instant of the last closed candle; it is read by the scrape and written by ingestion.
type lastClosedClock struct {
	mutex   sync.RWMutex
	instant time.Time
}

func (l *lastClosedClock) set(instant time.Time) {
	l.mutex.Lock()
	defer l.mutex.Unlock()
	l.instant = instant
}

func (l *lastClosedClock) get() time.Time {
	l.mutex.RLock()
	defer l.mutex.RUnlock()
	return l.instant
}
