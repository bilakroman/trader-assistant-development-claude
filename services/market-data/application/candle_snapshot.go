package application

import (
	"time"

	"trader-assistant/market-data/domain"
)

// TimestampLayout renders timestamps as UTC RFC 3339 with milliseconds and the Z suffix.
const TimestampLayout = "2006-01-02T15:04:05.000Z07:00"

// OpenTimeLayout renders candle open times, which are whole seconds.
const OpenTimeLayout = time.RFC3339

// CandleSnapshot is the wire shape of a candle (contracts/schemas/candle.schema.json).
type CandleSnapshot struct {
	Instrument string `json:"instrument"`
	Timeframe  string `json:"timeframe"`
	OpenTime   string `json:"open_time"`
	Open       string `json:"open"`
	High       string `json:"high"`
	Low        string `json:"low"`
	Close      string `json:"close"`
	IsClosed   bool   `json:"is_closed"`
	Source     string `json:"source"`
	Sequence   uint64 `json:"sequence"`
	Volume     string `json:"volume,omitempty"`
}

// NewCandleSnapshot translates a candle into its wire shape.
func NewCandleSnapshot(candle domain.Candle) CandleSnapshot {
	return CandleSnapshot{
		Instrument: candle.Instrument().String(),
		Timeframe:  candle.Timeframe().String(),
		OpenTime:   candle.OpenTime().Format(OpenTimeLayout),
		Open:       candle.Open().String(),
		High:       candle.High().String(),
		Low:        candle.Low().String(),
		Close:      candle.Close().String(),
		IsClosed:   candle.IsClosed(),
		Source:     string(candle.Source()),
		Sequence:   candle.Sequence(),
		Volume:     candle.Volume().String(),
	}
}
