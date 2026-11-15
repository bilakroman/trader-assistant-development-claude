//go:build integration

package integration

import (
	"context"
	"encoding/json"
	"net"
	"net/http"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/santhosh-tekuri/jsonschema/v6"
	"github.com/twmb/franz-go/pkg/kgo"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/entrypoints"
)

const (
	candlesTopic     = "market.candles.v1"
	testInstrument   = "TESTAA" // differs from the compose instance so the key TESTAA:M1 is ours alone
	wantClosed       = 4
	observeTimeout   = 60 * time.Second
	schemaURLPrefix  = "https://trader-assistant.local/contracts/v1/"
	defaultSchemaDir = "/contracts/schemas"
)

type message struct {
	Type    string `json:"type"`
	Payload struct {
		OpenTime string `json:"open_time"`
		Sequence uint64 `json:"sequence"`
	} `json:"payload"`
}

func schemaDir() string {
	if dir := os.Getenv("CONTRACTS_SCHEMA_DIR"); dir != "" {
		return dir
	}
	return defaultSchemaDir
}

func compileSchema(t *testing.T, name string) *jsonschema.Schema {
	t.Helper()
	compiler := jsonschema.NewCompiler()
	compiler.AssertFormat()
	for _, file := range []string{"common.schema.json", "candle.schema.json", "candle-message.schema.json"} {
		handle, err := os.Open(filepath.Join(schemaDir(), file))
		if err != nil {
			t.Fatal(err)
		}
		document, err := jsonschema.UnmarshalJSON(handle)
		_ = handle.Close()
		if err != nil {
			t.Fatal(err)
		}
		if err := compiler.AddResource(schemaURLPrefix+file, document); err != nil {
			t.Fatal(err)
		}
	}
	schema, err := compiler.Compile(schemaURLPrefix + name)
	if err != nil {
		t.Fatal(err)
	}
	return schema
}

func startService(t *testing.T, bootstrap string) (string, context.CancelFunc, <-chan error) {
	t.Helper()
	env := map[string]string{
		"KAFKA_BOOTSTRAP": bootstrap, "GENERATOR_INSTRUMENT": testInstrument, "GENERATOR_CANDLE_INTERVAL_MS": "200",
		"GENERATOR_HISTORY_CANDLES": "3", "GENERATOR_UPDATES_PER_CANDLE": "4",
	}
	config, err := entrypoints.NewConfig(func(name string) (string, bool) { value, found := env[name]; return value, found })
	if err != nil {
		t.Fatal(err)
	}
	service, err := entrypoints.NewService(config, adapters.NewJSONLogger(os.Stderr, "info", "market-data-test"))
	if err != nil {
		t.Fatal(err)
	}
	listener, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	done := make(chan error, 1)
	go func() { done <- service.Run(ctx, listener) }()
	return "http://" + listener.Addr().String(), cancel, done
}

func TestCandleStreamFollowsRulesOneToFour(t *testing.T) {
	bootstrap := os.Getenv("KAFKA_BOOTSTRAP")
	if bootstrap == "" {
		t.Fatal("KAFKA_BOOTSTRAP is required (make integration-market-data)")
	}
	messageSchema := compileSchema(t, "candle-message.schema.json")
	consumer, err := kgo.NewClient(kgo.SeedBrokers(strings.Split(bootstrap, ",")...), kgo.ConsumeTopics(candlesTopic),
		kgo.ConsumeResetOffset(kgo.NewOffset().AtEnd()))
	if err != nil {
		t.Fatal(err)
	}
	defer consumer.Close()
	// The first poll resolves the "latest" offset before the service starts producing.
	warmup, stop := context.WithTimeout(context.Background(), 3*time.Second)
	consumer.PollFetches(warmup)
	stop()

	baseURL, cancelService, done := startService(t, bootstrap)
	defer cancelService()

	var observed []message
	closed := 0
	ctx, cancel := context.WithTimeout(context.Background(), observeTimeout)
	defer cancel()
	for closed < wantClosed {
		fetches := consumer.PollFetches(ctx)
		if ctx.Err() != nil {
			t.Fatalf("timeout: observed %d messages, %d closed candles", len(observed), closed)
		}
		fetches.EachRecord(func(record *kgo.Record) {
			if string(record.Key) != testInstrument+":M1" {
				return
			}
			var document any
			if err := json.Unmarshal(record.Value, &document); err != nil {
				t.Fatalf("not JSON: %v", err)
			}
			if err := messageSchema.Validate(document); err != nil {
				t.Fatalf("schema violation: %v\n%s", err, record.Value)
			}
			var decoded message
			if err := json.Unmarshal(record.Value, &decoded); err != nil {
				t.Fatal(err)
			}
			observed = append(observed, decoded)
			if decoded.Type == "candle.closed" {
				closed++
			}
		})
	}
	assertStreamRules(t, observed)
	assertHistoryEndpoint(t, baseURL)

	cancelService()
	select {
	case err := <-done:
		if err != nil {
			t.Errorf("service stopped with error: %v", err)
		}
	case <-time.After(10 * time.Second):
		t.Error("service did not stop within 10 s")
	}
}

func assertStreamRules(t *testing.T, messages []message) {
	t.Helper()
	var lastSequence uint64
	var currentOpen time.Time
	currentClosed := true
	for index, current := range messages {
		openTime, err := time.Parse(time.RFC3339, current.Payload.OpenTime)
		if err != nil {
			t.Fatal(err)
		}
		if current.Payload.Sequence <= lastSequence { // rule 2
			t.Errorf("message %d: sequence %d does not exceed %d", index, current.Payload.Sequence, lastSequence)
		}
		lastSequence = current.Payload.Sequence
		switch {
		case index == 0:
		case openTime.Equal(currentOpen):
			if currentClosed { // rule 1: exactly one closed, and it is the last version
				t.Errorf("message %d: version after candle.closed of %s", index, openTime)
			}
		default:
			if !currentClosed { // rule 3
				t.Errorf("message %d: candle %s started before the previous one closed", index, openTime)
			}
			if !openTime.Equal(currentOpen.Add(time.Minute)) { // rule 4
				t.Errorf("message %d: open_time %s is not previous + 1 minute", index, openTime)
			}
		}
		currentOpen, currentClosed = openTime, current.Type == "candle.closed"
	}
}

func assertHistoryEndpoint(t *testing.T, baseURL string) {
	t.Helper()
	candleSchema := compileSchema(t, "candle.schema.json")
	response, err := http.Get(baseURL + "/api/v1/candles?instrument=" + testInstrument + "&timeframe=M1")
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = response.Body.Close() }()
	var list struct {
		Items []any `json:"items"`
	}
	if err := json.NewDecoder(response.Body).Decode(&list); err != nil {
		t.Fatal(err)
	}
	if response.StatusCode != http.StatusOK || len(list.Items) < 3 {
		t.Fatalf("status %d with %d items", response.StatusCode, len(list.Items))
	}
	for _, item := range list.Items {
		if err := candleSchema.Validate(item); err != nil {
			t.Errorf("history item violates the schema: %v", err)
		}
	}
}
