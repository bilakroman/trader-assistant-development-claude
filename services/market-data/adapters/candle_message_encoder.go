package adapters

import (
	"encoding/json"
	"fmt"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

const (
	messageTypeUpdated = "candle.updated"
	messageTypeClosed  = "candle.closed"
	producerName       = "market-data"
	schemaVersion      = 1
)

// IDSource provides unique message ids.
type IDSource interface {
	NewID() string
}

type candleMessage struct {
	MessageID     string                     `json:"message_id"`
	Type          string                     `json:"type"`
	SchemaVersion int                        `json:"schema_version"`
	ProducedAt    string                     `json:"produced_at"`
	Producer      string                     `json:"producer"`
	Payload       application.CandleSnapshot `json:"payload"`
}

// CandleMessageEncoder builds the key and value of a market.candles.v1 message.
type CandleMessageEncoder struct {
	clock application.Clock
	ids   IDSource
}

// NewCandleMessageEncoder creates the encoder.
func NewCandleMessageEncoder(clock application.Clock, ids IDSource) *CandleMessageEncoder {
	return &CandleMessageEncoder{clock: clock, ids: ids}
}

// Encode returns the partition key "<instrument>:<timeframe>" and the JSON value.
func (e *CandleMessageEncoder) Encode(candle domain.Candle) ([]byte, []byte, error) {
	messageType := messageTypeUpdated
	if candle.IsClosed() {
		messageType = messageTypeClosed
	}
	value, err := json.Marshal(candleMessage{
		MessageID:     e.ids.NewID(),
		Type:          messageType,
		SchemaVersion: schemaVersion,
		ProducedAt:    e.clock.Now().UTC().Format(application.TimestampLayout),
		Producer:      producerName,
		Payload:       application.NewCandleSnapshot(candle),
	})
	if err != nil {
		return nil, nil, fmt.Errorf("encode candle message: %w", err)
	}
	key := candle.Instrument().String() + ":" + candle.Timeframe().String()
	return []byte(key), value, nil
}
