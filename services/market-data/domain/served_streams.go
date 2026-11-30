package domain

import "sort"

// ServedStreams is the set of candle streams one instance serves: one instrument in several timeframes.
type ServedStreams struct {
	instrument Instrument
	timeframes []Timeframe
}

// NewServedStreams builds the set; M1 is always part of it because every other timeframe is aggregated from it. The
// timeframes are kept finest first, which is the order of publication of rule 6 of streams.md (M3, M5, M15, H1).
func NewServedStreams(instrument Instrument, timeframes []Timeframe) (ServedStreams, error) {
	base, err := NewTimeframe("M1")
	if err != nil {
		return ServedStreams{}, err
	}
	served := ServedStreams{instrument: instrument, timeframes: []Timeframe{base}}
	for _, timeframe := range timeframes {
		if !served.servesTimeframe(timeframe) {
			served.timeframes = append(served.timeframes, timeframe)
		}
	}
	sort.SliceStable(served.timeframes, func(i, j int) bool {
		return served.timeframes[i].Finer(served.timeframes[j])
	})
	return served, nil
}

// Serves tells whether the stream of the key is served.
func (s ServedStreams) Serves(key StreamKey) bool {
	return key.Instrument() == s.instrument && s.servesTimeframe(key.Timeframe())
}

// Instrument returns the served instrument.
func (s ServedStreams) Instrument() Instrument { return s.instrument }

// Timeframes returns the served timeframes, finest (M1) first.
func (s ServedStreams) Timeframes() []Timeframe {
	return append([]Timeframe(nil), s.timeframes...)
}

// Aggregated returns the served timeframes that are built from M1, finest first.
func (s ServedStreams) Aggregated() []Timeframe {
	var aggregated []Timeframe
	for _, timeframe := range s.timeframes {
		if !timeframe.IsBase() {
			aggregated = append(aggregated, timeframe)
		}
	}
	return aggregated
}

// Keys returns the key of every served stream.
func (s ServedStreams) Keys() []StreamKey {
	keys := make([]StreamKey, 0, len(s.timeframes))
	for _, timeframe := range s.timeframes {
		keys = append(keys, NewStreamKey(s.instrument, timeframe))
	}
	return keys
}

func (s ServedStreams) servesTimeframe(timeframe Timeframe) bool {
	for _, served := range s.timeframes {
		if served == timeframe {
			return true
		}
	}
	return false
}
