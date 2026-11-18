//go:build integration

// Package integration holds tests that need the Kafka broker of the compose stack.
package integration

import (
	"context"
	"errors"
	"fmt"
	"testing"
	"time"

	"github.com/twmb/franz-go/pkg/kadm"
	"github.com/twmb/franz-go/pkg/kgo"
)

const operationTimeout = 30 * time.Second

// adminSecret is the account that may create topics; application accounts may not.
const adminSecret = "kafka_admin_password"

// kafkaRoundTrip creates a temporary topic, sends one message through it,
// reads it back and deletes the topic.
type kafkaRoundTrip struct {
	bootstrap string
	topic     string
	admin     *kadm.Client
	adminConn *kgo.Client
	auth      kgo.Opt
}

func newKafkaRoundTrip(bootstrap string, authentication kgo.Opt) (*kafkaRoundTrip, error) {
	if bootstrap == "" {
		return nil, errors.New("bootstrap address is empty")
	}
	conn, err := kgo.NewClient(kgo.SeedBrokers(bootstrap), authentication)
	if err != nil {
		return nil, fmt.Errorf("create admin connection: %w", err)
	}
	return &kafkaRoundTrip{
		bootstrap: bootstrap,
		topic:     fmt.Sprintf("smoke.go.%d", time.Now().UnixNano()),
		auth:      authentication,
		admin:     kadm.NewClient(conn),
		adminConn: conn,
	}, nil
}

func (r *kafkaRoundTrip) close() { r.adminConn.Close() }

// createTopic is explicit because the broker does not auto-create topics.
func (r *kafkaRoundTrip) createTopic(ctx context.Context) error {
	response, err := r.admin.CreateTopic(ctx, 1, 1, nil, r.topic)
	if err != nil {
		return fmt.Errorf("create topic %s: %w", r.topic, err)
	}
	return response.Err
}

func (r *kafkaRoundTrip) deleteTopic(ctx context.Context) error {
	responses, err := r.admin.DeleteTopics(ctx, r.topic)
	if err != nil {
		return fmt.Errorf("delete topic %s: %w", r.topic, err)
	}
	return responses.Error()
}

// produce uses the delivery settings of contracts/streams.md: acks=all, idempotent producer.
func (r *kafkaRoundTrip) produce(ctx context.Context, key, value string) error {
	producer, err := kgo.NewClient(
		kgo.SeedBrokers(r.bootstrap),
		kgo.RequiredAcks(kgo.AllISRAcks()),
		kgo.DefaultProduceTopic(r.topic),
		r.auth,
	)
	if err != nil {
		return fmt.Errorf("create producer: %w", err)
	}
	defer producer.Close()
	record := &kgo.Record{Key: []byte(key), Value: []byte(value)}
	if err := producer.ProduceSync(ctx, record).FirstErr(); err != nil {
		return fmt.Errorf("produce: %w", err)
	}
	return nil
}

func (r *kafkaRoundTrip) consumeOne(ctx context.Context) (*kgo.Record, error) {
	consumer, err := kgo.NewClient(
		kgo.SeedBrokers(r.bootstrap),
		kgo.ConsumeTopics(r.topic),
		kgo.ConsumeResetOffset(kgo.NewOffset().AtStart()),
		r.auth,
	)
	if err != nil {
		return nil, fmt.Errorf("create consumer: %w", err)
	}
	defer consumer.Close()
	fetches := consumer.PollFetches(ctx)
	if err := fetches.Err(); err != nil {
		return nil, fmt.Errorf("poll: %w", err)
	}
	records := fetches.Records()
	if len(records) == 0 {
		return nil, errors.New("no record received")
	}
	return records[0], nil
}

func TestProduceAndConsumeOneMessage(t *testing.T) {
	bootstrap := bootstrapServers()[0]
	ctx, cancel := context.WithTimeout(context.Background(), operationTimeout)
	defer cancel()
	trip, err := newKafkaRoundTrip(bootstrap, saslOption(t, "admin", adminSecret))
	if err != nil {
		t.Fatal(err)
	}
	defer trip.close()
	if err := trip.createTopic(ctx); err != nil {
		t.Fatal(err)
	}
	defer func() {
		if err := trip.deleteTopic(context.Background()); err != nil {
			t.Error(err)
		}
	}()

	if err := trip.produce(ctx, "EURUSD:M1", `{"smoke": true}`); err != nil {
		t.Fatal(err)
	}
	record, err := trip.consumeOne(ctx)

	if err != nil {
		t.Fatal(err)
	}
	if string(record.Key) != "EURUSD:M1" || string(record.Value) != `{"smoke": true}` {
		t.Fatalf("unexpected record: key=%q value=%q", record.Key, record.Value)
	}
}
