package domain

// StreamKey identifies one candle stream: the sequence of candles of an instrument in a timeframe.
type StreamKey struct {
	instrument Instrument
	timeframe  Timeframe
}

// NewStreamKey combines an instrument and a timeframe.
func NewStreamKey(instrument Instrument, timeframe Timeframe) StreamKey {
	return StreamKey{instrument: instrument, timeframe: timeframe}
}

// Instrument returns the instrument.
func (k StreamKey) Instrument() Instrument { return k.instrument }

// Timeframe returns the timeframe.
func (k StreamKey) Timeframe() Timeframe { return k.timeframe }

// String renders the Kafka message key "<instrument>:<timeframe>".
func (k StreamKey) String() string {
	return k.instrument.String() + ":" + k.timeframe.String()
}
