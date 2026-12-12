//go:build integration

package integration

import (
	"context"
	"encoding/json"
	"io"
	"net"
	"net/http"
	"os"
	"strconv"
	"strings"
	"testing"
	"time"

	"github.com/santhosh-tekuri/jsonschema/v6"
	"github.com/twmb/franz-go/pkg/kgo"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/entrypoints"
)

const (
	candlesTopic       = "market.candles.v1"
	historyM1          = 4500
	historyM3          = 1500
	historyM5          = 900
	historyM15         = 300
	historyH1          = 75
	defaultListLimit   = 300
	firstStartDeadline = 60 * time.Second
	observeTimeout     = 90 * time.Second
	stopDeadline       = 10 * time.Second
	drainWindow        = 2 * time.Second
	candleIntervalMs   = "100"
	updatesPerCandle   = "2"
	closedAfterRestart = 3
)

var historyStart = time.Date(2026, 1, 5, 0, 0, 0, 0, time.UTC)

type payload struct {
	Instrument string  `json:"instrument"`
	Timeframe  string  `json:"timeframe"`
	OpenTime   string  `json:"open_time"`
	Open       string  `json:"open"`
	High       string  `json:"high"`
	Low        string  `json:"low"`
	Close      string  `json:"close"`
	IsClosed   bool    `json:"is_closed"`
	Source     string  `json:"source"`
	Sequence   uint64  `json:"sequence"`
	Volume     *string `json:"volume"`
}

type message struct {
	Type       string  `json:"type"`
	ProducedAt string  `json:"produced_at"`
	Payload    payload `json:"payload"`
}

// runningService is one in-process instance of market-data wired to the compose PostgreSQL and Kafka.
type runningService struct {
	baseURL string
	cancel  context.CancelFunc
	done    <-chan error
}

func startService(t *testing.T, instrument, schema string) *runningService {
	t.Helper()
	return startServiceWith(t, instrument, schema, nil)
}

// startServiceWith starts an instance; overrides replace or add environment variables of the defaults below.
func startServiceWith(t *testing.T, instrument, schema string, overrides map[string]string) *runningService {
	t.Helper()
	return startServiceLogging(t, instrument, schema, overrides, os.Stderr)
}

// startServiceLogging is startServiceWith with the service log written to logOutput.
func startServiceLogging(t *testing.T, instrument, schema string, overrides map[string]string, logOutput io.Writer) *runningService {
	t.Helper()
	env := map[string]string{
		"KAFKA_BOOTSTRAP": strings.Join(bootstrapServers(), ","), "KAFKA_USERNAME": "market-data",
		"KAFKA_PASSWORD_FILE": secretPath("kafka_market_data_password"),
		"DATABASE_HOST":       envOrDefault("DATABASE_HOST", defaultDatabase), "DATABASE_PASSWORD_FILE": secretPath("db_market_data_password"),
		"DATABASE_SCHEMA": schema, "MARKET_INSTRUMENT": instrument,
		"GENERATOR_CANDLE_INTERVAL_MS": candleIntervalMs, "GENERATOR_UPDATES_PER_CANDLE": updatesPerCandle,
		"GENERATOR_HISTORY_CANDLES": strconv.Itoa(historyM1),
	}
	for name, value := range overrides {
		env[name] = value
	}
	config, err := entrypoints.NewConfig(func(name string) (string, bool) { value, found := env[name]; return value, found })
	if err != nil {
		t.Fatal(err)
	}
	service, err := entrypoints.NewService(config, adapters.NewJSONLogger(logOutput, "info", "market-data"))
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
	running := &runningService{baseURL: "http://" + listener.Addr().String(), cancel: cancel, done: done}
	t.Cleanup(cancel)
	return running
}

func (s *runningService) waitReady(t *testing.T, deadline time.Duration) time.Duration {
	t.Helper()
	started := time.Now()
	for time.Since(started) < deadline {
		select {
		case err := <-s.done:
			t.Fatalf("service stopped while starting: %v", err)
		default:
		}
		if response, err := http.Get(s.baseURL + "/health/ready"); err == nil {
			_ = response.Body.Close()
			if response.StatusCode == http.StatusOK {
				return time.Since(started)
			}
		}
		time.Sleep(200 * time.Millisecond)
	}
	t.Fatalf("service not ready within %s", deadline)
	return 0
}

func (s *runningService) stop(t *testing.T) {
	t.Helper()
	s.cancel()
	select {
	case err := <-s.done:
		if err != nil {
			t.Errorf("service stopped with error: %v", err)
		}
	case <-time.After(stopDeadline):
		t.Fatalf("service did not stop within %s", stopDeadline)
	}
}

// stream collects the candle messages of one instrument from the topic, validated against the schema.
type stream struct {
	consumer   *kgo.Client
	schema     *jsonschema.Schema
	instrument string
	messages   []message
}

func newStream(t *testing.T, instrument string) *stream {
	t.Helper()
	consumer, err := kgo.NewClient(kgo.SeedBrokers(bootstrapServers()...), kgo.ConsumeTopics(candlesTopic),
		kgo.ConsumeResetOffset(kgo.NewOffset().AtEnd()), saslOption(t, "gateway", "kafka_gateway_password"))
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(consumer.Close)
	// The first poll resolves the "latest" offset before the service starts producing.
	warmup, stop := context.WithTimeout(context.Background(), 3*time.Second)
	consumer.PollFetches(warmup)
	stop()
	return &stream{consumer: consumer, schema: compileSchema(t, "candle-message.schema.json"), instrument: instrument}
}

// collectUntil reads until done reports true or the timeout passes.
func (s *stream) collectUntil(t *testing.T, timeout time.Duration, done func([]message) bool) {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()
	for !done(s.messages) {
		fetches := s.consumer.PollFetches(ctx)
		if ctx.Err() != nil {
			t.Fatalf("timeout after %s: %d messages observed", timeout, len(s.messages))
		}
		fetches.EachRecord(s.accept(t))
	}
}

// drain reads whatever is still in flight, for a fixed window.
func (s *stream) drain(t *testing.T) {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), drainWindow)
	defer cancel()
	for ctx.Err() == nil {
		s.consumer.PollFetches(ctx).EachRecord(s.accept(t))
	}
}

func (s *stream) accept(t *testing.T) func(*kgo.Record) {
	return func(record *kgo.Record) {
		if !strings.HasPrefix(string(record.Key), s.instrument+":") {
			return
		}
		var document any
		if err := json.Unmarshal(record.Value, &document); err != nil {
			t.Fatalf("not JSON: %v", err)
		}
		if err := s.schema.Validate(document); err != nil {
			t.Fatalf("schema violation: %v\n%s", err, record.Value)
		}
		var decoded message
		if err := json.Unmarshal(record.Value, &decoded); err != nil {
			t.Fatal(err)
		}
		if want := decoded.Payload.Instrument + ":" + decoded.Payload.Timeframe; string(record.Key) != want {
			t.Errorf("key %s does not match the payload %s", record.Key, want)
		}
		s.messages = append(s.messages, decoded)
	}
}

func countClosed(messages []message, timeframe string) int {
	closed := 0
	for _, candidate := range messages {
		if candidate.Type == "candle.closed" && candidate.Payload.Timeframe == timeframe {
			closed++
		}
	}
	return closed
}

func TestMarketDataHistoryStreamRulesAndRestart(t *testing.T) {
	instrument := uniqueInstrument()
	schema := isolatedSchema(t)
	candleSchema, errorSchema := compileSchema(t, "candle.schema.json"), compileSchema(t, "error.schema.json")
	observed := newStream(t, instrument)

	first := startService(t, instrument, schema)
	elapsed := first.waitReady(t, firstStartDeadline)
	t.Logf("first start with an empty database was ready after %s", elapsed)
	assertHistoryRows(t, schema, instrument)
	for _, timeframe := range []string{"M1", "M3", "M5", "M15", "H1"} {
		assertHistoryEndpoint(t, first.baseURL, instrument, timeframe, candleSchema)
	}
	assertNotFound(t, first.baseURL, "GBPUSD", "M1", errorSchema)

	observed.collectUntil(t, observeTimeout, func(messages []message) bool { return countClosed(messages, "M15") >= 1 })
	first.stop(t)
	observed.drain(t)
	beforeRestart := len(observed.messages)
	lastClosed, highest := databaseState(t, schema, instrument)

	second := startService(t, instrument, schema)
	second.waitReady(t, firstStartDeadline)
	observed.collectUntil(t, observeTimeout, func(messages []message) bool {
		return countClosed(messages[beforeRestart:], "M1") >= closedAfterRestart
	})
	second.stop(t)
	observed.drain(t)

	assertStreamRules(t, observed.messages)
	assertRestartContinues(t, observed.messages, beforeRestart, lastClosed, highest)
	assertAggregation(t, observed.messages)
}

func assertHistoryRows(t *testing.T, schema, instrument string) {
	t.Helper()
	connection := databaseConnection(t)
	defer func() { _ = connection.Close(context.Background()) }()
	liveStart := historyStart.Add(historyM1 * time.Minute)
	rows, err := connection.Query(context.Background(),
		"SELECT timeframe, count(*) FROM "+schema+".candles WHERE instrument = $1 AND is_closed AND open_time < $2 GROUP BY timeframe",
		instrument, liveStart)
	if err != nil {
		t.Fatal(err)
	}
	counts := map[string]int{}
	for rows.Next() {
		var timeframe string
		var count int
		if err := rows.Scan(&timeframe, &count); err != nil {
			t.Fatal(err)
		}
		counts[timeframe] = count
	}
	rows.Close()
	if counts["M1"] != historyM1 || counts["M3"] != historyM3 || counts["M5"] != historyM5 || counts["M15"] != historyM15 || counts["H1"] != historyH1 {
		t.Errorf("history rows %v, want M1 %d M3 %d M5 %d M15 %d H1 %d", counts, historyM1, historyM3, historyM5, historyM15, historyH1)
	}
}

func assertHistoryEndpoint(t *testing.T, baseURL, instrument, timeframe string, candleSchema *jsonschema.Schema) {
	t.Helper()
	response, err := http.Get(baseURL + "/api/v1/candles?instrument=" + instrument + "&timeframe=" + timeframe)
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
	if want := expectedHistoryItems[timeframe]; response.StatusCode != http.StatusOK || len(list.Items) != want {
		t.Fatalf("%s: status %d with %d items, want %d", timeframe, response.StatusCode, len(list.Items), want)
	}
	for _, item := range list.Items {
		if err := candleSchema.Validate(item); err != nil {
			t.Errorf("%s: history item violates the schema: %v", timeframe, err)
		}
	}
}

func assertNotFound(t *testing.T, baseURL, instrument, timeframe string, errorSchema *jsonschema.Schema) {
	t.Helper()
	response, err := http.Get(baseURL + "/api/v1/candles?instrument=" + instrument + "&timeframe=" + timeframe)
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = response.Body.Close() }()
	var body map[string]any
	if err := json.NewDecoder(response.Body).Decode(&body); err != nil {
		t.Fatal(err)
	}
	if response.StatusCode != http.StatusNotFound {
		t.Fatalf("%s %s: status %d", instrument, timeframe, response.StatusCode)
	}
	if got := response.Header.Get("Content-Type"); got != "application/problem+json" {
		t.Errorf("content type %s", got)
	}
	if err := errorSchema.Validate(body); err != nil {
		t.Errorf("problem violates the schema: %v", err)
	}
}

// databaseState returns the open time of the last closed M1 candle and the highest sequence of every key.
func databaseState(t *testing.T, schema, instrument string) (time.Time, map[string]uint64) {
	t.Helper()
	connection := databaseConnection(t)
	defer func() { _ = connection.Close(context.Background()) }()
	var lastClosed time.Time
	err := connection.QueryRow(context.Background(),
		"SELECT max(open_time) FROM "+schema+".candles WHERE instrument = $1 AND timeframe = 'M1' AND is_closed", instrument).Scan(&lastClosed)
	if err != nil {
		t.Fatal(err)
	}
	highest := map[string]uint64{}
	rows, err := connection.Query(context.Background(),
		"SELECT timeframe, max(sequence) FROM "+schema+".candles WHERE instrument = $1 GROUP BY timeframe", instrument)
	if err != nil {
		t.Fatal(err)
	}
	defer rows.Close()
	for rows.Next() {
		var timeframe string
		var sequence int64
		if err := rows.Scan(&timeframe, &sequence); err != nil {
			t.Fatal(err)
		}
		highest[timeframe] = uint64(sequence)
	}
	return lastClosed.UTC(), highest
}

// expectedHistoryItems is what the default request returns after the first start: the 300 most recent candles, or all
// of them when there are fewer (75 closed H1 candles of the history and the one in progress).
var expectedHistoryItems = map[string]int{"M1": defaultListLimit, "M3": defaultListLimit, "M5": defaultListLimit, "M15": defaultListLimit, "H1": historyH1 + 1}

var timeframeMinutes = map[string]int{"M1": 1, "M3": 3, "M5": 5, "M15": 15, "H1": 60}

func parseOpenTime(t *testing.T, text string) time.Time {
	t.Helper()
	parsed, err := time.Parse(time.RFC3339, text)
	if err != nil {
		t.Fatal(err)
	}
	return parsed
}

// assertStreamRules checks rules 1 to 4 of market.candles.v1 for every key; rule 5 concerns consumers only.
func assertStreamRules(t *testing.T, messages []message) {
	t.Helper()
	type position struct {
		open     time.Time
		closed   bool
		sequence uint64
		seen     bool
	}
	state := map[string]*position{}
	for index, current := range messages {
		timeframe := current.Payload.Timeframe
		openTime := parseOpenTime(t, current.Payload.OpenTime)
		if !openTime.Equal(openTime.Truncate(time.Duration(timeframeMinutes[timeframe]) * time.Minute)) {
			t.Errorf("message %d: %s open_time %s is not aligned", index, timeframe, openTime)
		}
		if (current.Type == "candle.closed") != current.Payload.IsClosed {
			t.Errorf("message %d: type %s but is_closed %v", index, current.Type, current.Payload.IsClosed)
		}
		last, found := state[timeframe]
		if !found {
			last = &position{}
			state[timeframe] = last
		}
		if current.Payload.Sequence <= last.sequence { // rule 2
			t.Errorf("message %d: %s sequence %d does not exceed %d", index, timeframe, current.Payload.Sequence, last.sequence)
		}
		switch {
		case !last.seen:
		case openTime.Equal(last.open):
			if last.closed { // rule 1: exactly one closed, and it is the last version
				t.Errorf("message %d: %s version after candle.closed of %s", index, timeframe, openTime)
			}
		default:
			if !last.closed { // rule 3
				t.Errorf("message %d: %s candle %s started before the previous one closed", index, timeframe, openTime)
			}
			if !openTime.Equal(last.open.Add(time.Duration(timeframeMinutes[timeframe]) * time.Minute)) { // rule 4
				t.Errorf("message %d: %s open_time %s is not previous + %d min", index, timeframe, openTime, timeframeMinutes[timeframe])
			}
		}
		*last = position{open: openTime, closed: current.Type == "candle.closed", sequence: current.Payload.Sequence, seen: true}
	}
}

// assertAggregation checks rule 6: every M3, M5 and M15 version equals the aggregate of the M1 versions seen before it.
func assertAggregation(t *testing.T, messages []message) {
	t.Helper()
	latest := map[time.Time]payload{}
	checked := map[string]int{}
	for index, current := range messages {
		openTime := parseOpenTime(t, current.Payload.OpenTime)
		if current.Payload.Timeframe == "M1" {
			latest[openTime] = current.Payload
			continue
		}
		expected, ok := expectedAggregate(t, latest, openTime, timeframeMinutes[current.Payload.Timeframe])
		if !ok {
			t.Errorf("message %d: %s %s has no M1 candle to aggregate", index, current.Payload.Timeframe, openTime)
			continue
		}
		got := current.Payload
		if got.Open != expected.Open || got.High != expected.High || got.Low != expected.Low || got.Close != expected.Close || got.IsClosed != expected.IsClosed {
			t.Errorf("message %d: %s %s is %+v, aggregate of M1 is %+v", index, got.Timeframe, openTime, got, expected)
		}
		checked[got.Timeframe]++
	}
	if checked["M3"] == 0 || checked["M5"] == 0 || checked["M15"] == 0 {
		t.Errorf("aggregates checked: %v", checked)
	}
}

func expectedAggregate(t *testing.T, latest map[time.Time]payload, start time.Time, minutes int) (payload, bool) {
	t.Helper()
	var result payload
	count := 0
	for offset := 0; offset < minutes; offset++ {
		candle, found := latest[start.Add(time.Duration(offset)*time.Minute)]
		if !found {
			break
		}
		if count == 0 {
			result.Open, result.High, result.Low = candle.Open, candle.High, candle.Low
		}
		result.High, result.Low = pickExtreme(t, result.High, candle.High, true), pickExtreme(t, result.Low, candle.Low, false)
		result.Close, result.IsClosed = candle.Close, candle.IsClosed
		count++
	}
	result.IsClosed = result.IsClosed && count == minutes
	return result, count > 0
}

func pickExtreme(t *testing.T, a, b string, wantHigher bool) string {
	t.Helper()
	left, right := points(t, a), points(t, b)
	if (right > left) == wantHigher && right != left {
		return b
	}
	return a
}

func points(t *testing.T, price string) int64 {
	t.Helper()
	value, err := strconv.ParseInt(strings.Replace(price, ".", "", 1), 10, 64)
	if err != nil {
		t.Fatal(err)
	}
	return value
}

// assertRestartContinues checks that after a restart M1 continues with the candle after the last closed one and
// that the sequence of every key continues above everything stored before.
func assertRestartContinues(t *testing.T, messages []message, restartIndex int, lastClosed time.Time, highest map[string]uint64) {
	t.Helper()
	after := messages[restartIndex:]
	if len(after) == 0 {
		t.Fatal("no messages after the restart")
	}
	firstBySeq := map[string]uint64{}
	var firstM1 time.Time
	for _, current := range after {
		timeframe := current.Payload.Timeframe
		if _, seen := firstBySeq[timeframe]; !seen {
			firstBySeq[timeframe] = current.Payload.Sequence
		}
		if timeframe == "M1" && firstM1.IsZero() {
			firstM1 = parseOpenTime(t, current.Payload.OpenTime)
		}
	}
	if want := lastClosed.Add(time.Minute); !firstM1.Equal(want) {
		t.Errorf("first M1 candle after the restart opens at %s, want %s", firstM1, want)
	}
	for _, timeframe := range []string{"M1", "M3", "M5", "M15", "H1"} {
		if first, seen := firstBySeq[timeframe]; seen && first != highest[timeframe]+1 {
			t.Errorf("%s: first sequence after the restart is %d, want %d", timeframe, first, highest[timeframe]+1)
		}
	}
}
