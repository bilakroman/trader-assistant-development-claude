package adapters

import (
	"context"
	"fmt"

	"github.com/twmb/franz-go/pkg/kgo"

	"trader-assistant/market-data/domain"
)

// CandlesTopic is the topic created by the deployment.
const CandlesTopic = "market.candles.v1"

// KafkaCandlePublisher produces candle messages with acks=all and an idempotent producer.
type KafkaCandlePublisher struct {
	client  *kgo.Client
	encoder *CandleMessageEncoder
}

// NewKafkaCandlePublisher connects a producer to the brokers.
func NewKafkaCandlePublisher(brokers []string, credentials KafkaCredentials, encoder *CandleMessageEncoder) (*KafkaCandlePublisher, error) {
	options := append([]kgo.Opt{
		kgo.SeedBrokers(brokers...),
		kgo.DefaultProduceTopic(CandlesTopic),
		kgo.RequiredAcks(kgo.AllISRAcks()),
		// Messages are small. The broker image cannot load Snappy's native library (read-only, no-exec /tmp),
		// and franz-go prefers Snappy, so compressed batches would fail with UNKNOWN_SERVER_ERROR.
		kgo.ProducerBatchCompression(kgo.NoCompression()),
	}, credentials.clientOptions()...)
	client, err := kgo.NewClient(options...)
	if err != nil {
		return nil, fmt.Errorf("create kafka client: %w", err)
	}
	return &KafkaCandlePublisher{client: client, encoder: encoder}, nil
}

// Publish sends one candle version and waits for the broker acknowledgement.
func (p *KafkaCandlePublisher) Publish(ctx context.Context, candle domain.Candle) error {
	key, value, err := p.encoder.Encode(candle)
	if err != nil {
		return err
	}
	if err := p.client.ProduceSync(ctx, &kgo.Record{Key: key, Value: value}).FirstErr(); err != nil {
		return fmt.Errorf("produce candle: %w", err)
	}
	return nil
}

// PublishAll sends the versions in one produce request, in order, and waits for the broker acknowledgement.
func (p *KafkaCandlePublisher) PublishAll(ctx context.Context, candles []domain.Candle) error {
	records := make([]*kgo.Record, 0, len(candles))
	for _, candle := range candles {
		key, value, err := p.encoder.Encode(candle)
		if err != nil {
			return err
		}
		records = append(records, &kgo.Record{Key: key, Value: value})
	}
	if err := p.client.ProduceSync(ctx, records...).FirstErr(); err != nil {
		return fmt.Errorf("produce candles: %w", err)
	}
	return nil
}

// Ping checks that the broker answers.
func (p *KafkaCandlePublisher) Ping(ctx context.Context) error {
	if err := p.client.Ping(ctx); err != nil {
		return fmt.Errorf("ping kafka: %w", err)
	}
	return nil
}

// Close flushes and closes the producer.
func (p *KafkaCandlePublisher) Close() {
	p.client.Close()
}
