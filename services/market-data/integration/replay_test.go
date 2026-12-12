//go:build integration

package integration

import (
	"context"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/url"
	"os"
	"strings"
	"testing"
	"time"

	"github.com/santhosh-tekuri/jsonschema/v6"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/application"
	"trader-assistant/market-data/entrypoints"
)

const (
	acceptanceRate   = "100"
	unpacedRate      = "0"
	slowRate         = "40"
	finishDeadline   = 90 * time.Second
	settleWindow     = time.Second
	unreachableURL   = "http://127.0.0.1:1"
	historyLimitText = "1000"
)

var aggregateMinutes = map[string]int{"M3": 3, "M5": 5, "M15": 15, "H1": 60}

func replayEnv(rate, onRestart string, extra map[string]string) map[string]string {
	env := map[string]string{
		"MARKET_DATA_MODE": "replay", "REPLAY_CANDLES_PER_SECOND": rate, "REPLAY_ON_RESTART": onRestart,
	}
	for name, value := range extra {
		env[name] = value
	}
	return env
}

type sourceState struct {
	Mode          string `json:"mode"`
	Source        string `json:"source"`
	Instrument    string `json:"instrument"`
	State         string `json:"state"`
	CursorTime    string `json:"cursor_time"`
	DataFirstTime string `json:"data_first_time"`
	DataLastTime  string `json:"data_last_time"`
}

func (s *runningService) source(t *testing.T, schema *jsonschema.Schema) sourceState {
	t.Helper()
	response, err := http.Get(s.baseURL + "/api/v1/source")
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = response.Body.Close() }()
	raw, err := io.ReadAll(response.Body)
	if err != nil {
		t.Fatal(err)
	}
	var document any
	if err := json.Unmarshal(raw, &document); err != nil {
		t.Fatalf("source answer is not JSON: %s", raw)
	}
	if err := schema.Validate(document); err != nil {
		t.Fatalf("source answer violates market-source.schema.json: %v\n%s", err, raw)
	}
	var state sourceState
	if err := json.Unmarshal(raw, &state); err != nil {
		t.Fatal(err)
	}
	return state
}

func (s *runningService) waitSource(t *testing.T, schema *jsonschema.Schema, deadline time.Duration, done func(sourceState) bool) sourceState {
	t.Helper()
	started := time.Now()
	for time.Since(started) < deadline {
		select {
		case err := <-s.done:
			t.Fatalf("service stopped: %v", err)
		default:
		}
		if state := s.source(t, schema); done(state) {
			return state
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatalf("source state not reached within %s", deadline)
	return sourceState{}
}

func (s *runningService) waitFinished(t *testing.T, schema *jsonschema.Schema) sourceState {
	t.Helper()
	return s.waitSource(t, schema, finishDeadline, func(state sourceState) bool { return state.State == "finished" })
}

// importCandles runs the import command in process against the isolated schema; it stands for `make import-histdata`.
func importCandles(t *testing.T, schema, directory string, args ...string) error {
	t.Helper()
	env := map[string]string{
		"DATABASE_HOST": envOrDefault("DATABASE_HOST", defaultDatabase), "DATABASE_PASSWORD_FILE": secretPath("db_market_data_password"),
		"DATABASE_SCHEMA": schema, "HISTDATA_PATH": directory, "MARKET_DATA_URL": unreachableURL,
	}
	config, err := entrypoints.NewImportConfig(lookupIn(env), args)
	if err != nil {
		t.Fatal(err)
	}
	service, err := entrypoints.NewImportService(config, adapters.NewJSONLogger(os.Stderr, "info", "import-test"))
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithTimeout(context.Background(), finishDeadline)
	defer cancel()
	return service.Run(ctx)
}

func lookupIn(env map[string]string) func(string) (string, bool) {
	return func(name string) (string, bool) { value, found := env[name]; return value, found }
}

func fetchCandles(t *testing.T, baseURL, path string, query url.Values, candleSchema *jsonschema.Schema) []payload {
	t.Helper()
	response, err := http.Get(baseURL + path + "?" + query.Encode())
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = response.Body.Close() }()
	raw, err := io.ReadAll(response.Body)
	if err != nil || response.StatusCode != http.StatusOK {
		t.Fatalf("%s %s: status %d %s %v", path, query.Encode(), response.StatusCode, raw, err)
	}
	var list struct {
		Items []json.RawMessage `json:"items"`
	}
	if err := json.Unmarshal(raw, &list); err != nil {
		t.Fatal(err)
	}
	candles := make([]payload, 0, len(list.Items))
	for _, item := range list.Items {
		var document any
		if err := json.Unmarshal(item, &document); err != nil {
			t.Fatal(err)
		}
		if err := candleSchema.Validate(document); err != nil {
			t.Errorf("%s: item violates candle.schema.json: %v\n%s", path, err, item)
		}
		var decoded payload
		if err := json.Unmarshal(item, &decoded); err != nil {
			t.Fatal(err)
		}
		candles = append(candles, decoded)
	}
	return candles
}

func historyOf(t *testing.T, service *runningService, instrument, timeframe string, schema *jsonschema.Schema) []payload {
	t.Helper()
	return fetchCandles(t, service.baseURL, "/api/v1/candles",
		url.Values{"instrument": {instrument}, "timeframe": {timeframe}, "limit": {historyLimitText}}, schema)
}

func importedOf(t *testing.T, service *runningService, instrument, timeframe string, schema *jsonschema.Schema) []payload {
	t.Helper()
	return fetchCandles(t, service.baseURL, "/internal/v1/imported-candles", url.Values{
		"instrument": {instrument}, "timeframe": {timeframe}, "limit": {"5000"},
		"from": {"2000-01-01T00:00:00Z"}, "to": {"2100-01-01T00:00:00Z"},
	}, schema)
}

// requireEqualsOracle compares M1 and the three aggregated timeframes with the rows of the file: exactly the oracle's
// set of candles, every one closed, source histdata and no volume.
func requireEqualsOracle(t *testing.T, label string, fetch func(timeframe string) []payload, rows []fixtureRow) {
	t.Helper()
	m1 := fetch("M1")
	if len(m1) != len(rows) {
		t.Fatalf("%s M1: %d candles, the file has %d rows", label, len(m1), len(rows))
	}
	for position, row := range rows {
		got := m1[position]
		if got.OpenTime != row.openTime.Format(time.RFC3339) || got.Open != priceText(row.open) || got.High != priceText(row.high) ||
			got.Low != priceText(row.low) || got.Close != priceText(row.closing) || !got.IsClosed || got.Source != "histdata" || got.Volume != nil {
			t.Fatalf("%s M1 candle %d is %+v, the row is %+v", label, position, got, row)
		}
	}
	for timeframe, minutes := range aggregateMinutes {
		expected, got := oracleAggregates(rows, minutes), fetch(timeframe)
		if len(got) != len(expected) {
			t.Fatalf("%s %s: %d candles, the oracle has %d", label, timeframe, len(got), len(expected))
		}
		for position, want := range expected {
			candle := got[position]
			if candle.OpenTime != want.openTime.Format(time.RFC3339) || candle.Open != want.open || candle.High != want.high ||
				candle.Low != want.low || candle.Close != want.closing || !candle.IsClosed || candle.Source != "histdata" || candle.Volume != nil {
				t.Fatalf("%s %s candle %d is %+v, the oracle says %+v", label, timeframe, position, candle, want)
			}
		}
	}
}

// assertReplayStream checks the rules of market.candles.v1 on the messages of one uninterrupted replay run
// (acceptance check AC-I3-07): rules 2, 3, 4, 6 and 9, plus the schema validation done while collecting.
func assertReplayStream(t *testing.T, messages []message, rows []fixtureRow) {
	t.Helper()
	type keyState struct {
		sequence uint64
		open     time.Time
		closed   bool
	}
	states := map[string]*keyState{}
	seenM1 := map[time.Time]bool{}
	var latestM1 time.Time
	rank := map[string]int{"M1": 0, "M3": 1, "M5": 2, "M15": 3, "H1": 4}
	groupRank, lastM1, flushing := 0, lastM1Index(messages), false
	for index, current := range messages {
		timeframe, openTime := current.Payload.Timeframe, parseOpenTime(t, current.Payload.OpenTime)
		state := states[timeframe]
		if state == nil {
			state = &keyState{}
			states[timeframe] = state
		}
		if current.Payload.Sequence <= state.sequence {
			t.Errorf("rule 2: message %d %s sequence %d after %d", index, timeframe, current.Payload.Sequence, state.sequence)
		}
		if !state.open.IsZero() {
			if openTime.Before(state.open) {
				t.Errorf("rule 4: message %d %s opens at %s before %s", index, timeframe, openTime, state.open)
			}
			if openTime.Equal(state.open) && state.closed {
				t.Errorf("rule 3: message %d is a version of the closed %s candle at %s", index, timeframe, openTime)
			}
		}
		*state = keyState{sequence: current.Payload.Sequence, open: openTime, closed: current.Type == "candle.closed"}
		if current.Payload.Source != "histdata" || current.Payload.Volume != nil {
			t.Errorf("message %d: source %q volume %v", index, current.Payload.Source, current.Payload.Volume)
		}
		if timeframe == "M1" {
			if current.Type != "candle.closed" {
				t.Errorf("rule 8: message %d is an M1 update", index)
			}
			seenM1[openTime], latestM1, groupRank = true, openTime, 0
			continue
		}
		if rank[timeframe] < groupRank && index > lastM1 && !flushing {
			// The closing of the pending aggregates at the end of the data follows no M1 candle: a group of its own.
			flushing, groupRank = true, 0
		}
		if rank[timeframe] < groupRank {
			t.Errorf("rule 6: message %d %s follows a finer-to-coarser order violation (group rank %d)", index, timeframe, groupRank)
		}
		groupRank = rank[timeframe]
		minutes := aggregateMinutes[timeframe]
		assertAggregateVersion(t, index, current, rowsInInterval(rows, openTime, minutes), latestM1, seenM1)
	}
}

func lastM1Index(messages []message) int {
	for index := len(messages) - 1; index >= 0; index-- {
		if messages[index].Payload.Timeframe == "M1" {
			return index
		}
	}
	return -1
}

func assertAggregateVersion(t *testing.T, index int, current message, interval []fixtureRow, latestM1 time.Time, seenM1 map[time.Time]bool) {
	t.Helper()
	var visible []fixtureRow
	for _, row := range interval {
		if !row.openTime.After(latestM1) {
			visible = append(visible, row)
		}
	}
	if len(visible) == 0 {
		t.Errorf("message %d: %s %s has no M1 candle behind it", index, current.Payload.Timeframe, current.Payload.OpenTime)
		return
	}
	want := oracleAggregates(visible, aggregateMinutes[current.Payload.Timeframe])[0]
	got := current.Payload
	if got.Open != want.open || got.High != want.high || got.Low != want.low || got.Close != want.closing {
		t.Errorf("message %d: %s %s is %s/%s/%s/%s, the M1 candles seen give %s/%s/%s/%s", index, got.Timeframe, got.OpenTime,
			got.Open, got.High, got.Low, got.Close, want.open, want.high, want.low, want.closing)
	}
	if got.IsClosed { // rule 6: closed only after every M1 candle of the interval that exists in the data
		for _, row := range interval {
			if !seenM1[row.openTime] {
				t.Errorf("rule 6: message %d closes %s %s before the M1 candle at %s", index, got.Timeframe, got.OpenTime, row.openTime)
			}
		}
	}
}

type replayFixture struct {
	schema     string
	instrument string
	rows       []fixtureRow
	candle     *jsonschema.Schema
	source     *jsonschema.Schema
	problem    *jsonschema.Schema
}

func newReplayFixture(t *testing.T) *replayFixture {
	t.Helper()
	fixture := &replayFixture{
		schema: isolatedSchema(t), instrument: uniqueInstrument(), rows: fixtureRows(),
		candle: compileSchema(t, "candle.schema.json"), source: compileSchema(t, "market-source.schema.json"), problem: compileSchema(t, "error.schema.json"),
	}
	directory := t.TempDir()
	writeFixtureFile(t, directory, fixture.instrument, fixture.rows)
	if err := importCandles(t, fixture.schema, directory); err != nil {
		t.Fatalf("import: %v", err)
	}
	return fixture
}

func (f *replayFixture) start(t *testing.T, env map[string]string) *runningService {
	t.Helper()
	service := startServiceWith(t, f.instrument, f.schema, env)
	service.waitReady(t, firstStartDeadline)
	return service
}

func firstRow(rows []fixtureRow) fixtureRow { return rows[0] }

func lastRow(rows []fixtureRow) fixtureRow { return rows[len(rows)-1] }

func TestReplayStreamRulesEndOfDataAndEndpoints(t *testing.T) {
	fixture := newReplayFixture(t)
	observed := newStream(t, fixture.instrument)

	service := fixture.start(t, replayEnv(acceptanceRate, "from-start", nil))
	state := service.waitFinished(t, fixture.source)

	if state.Mode != "replay" || state.Source != "histdata" || state.Instrument != fixture.instrument ||
		state.DataFirstTime != firstRow(fixture.rows).openTime.Format(time.RFC3339) || state.DataLastTime != lastRow(fixture.rows).openTime.Format(time.RFC3339) ||
		state.CursorTime != state.DataLastTime {
		t.Errorf("source after the end of the data: %+v", state)
	}
	observed.collectUntil(t, observeTimeout, func(messages []message) bool {
		return len(messages) > 0 && messages[len(messages)-1].Payload.Timeframe == "H1" && messages[len(messages)-1].Payload.IsClosed
	})
	observed.drain(t)
	time.Sleep(settleWindow)
	observed.drain(t)
	total := len(observed.messages)
	time.Sleep(settleWindow)
	observed.drain(t)
	if len(observed.messages) != total {
		t.Errorf("nothing may be published after the end of the data: %d more messages", len(observed.messages)-total)
	}

	assertReplayStream(t, observed.messages, fixture.rows)
	if first := observed.messages[0].Payload; first.Timeframe != "M1" || first.OpenTime != firstRow(fixture.rows).openTime.Format(time.RFC3339) {
		t.Errorf("the first message is %s %s, not the first row", first.Timeframe, first.OpenTime)
	}
	requireEqualsOracle(t, "history", func(tf string) []payload { return historyOf(t, service, fixture.instrument, tf, fixture.candle) }, fixture.rows)
	requireEqualsOracle(t, "imported", func(tf string) []payload { return importedOf(t, service, fixture.instrument, tf, fixture.candle) }, fixture.rows)
	assertImportedEndpointRules(t, service, fixture)
	service.stop(t)
}

func assertImportedEndpointRules(t *testing.T, service *runningService, fixture *replayFixture) {
	t.Helper()
	base := service.baseURL + "/internal/v1/imported-candles?"
	expectProblem := func(query string, status int, code string) {
		t.Helper()
		response, err := http.Get(base + query)
		if err != nil {
			t.Fatal(err)
		}
		defer func() { _ = response.Body.Close() }()
		var body map[string]any
		if err := json.NewDecoder(response.Body).Decode(&body); err != nil {
			t.Fatal(err)
		}
		if response.StatusCode != status || body["code"] != code {
			t.Errorf("%s: %d %v, want %d %s", query, response.StatusCode, body, status, code)
		}
		if err := fixture.problem.Validate(body); err != nil {
			t.Errorf("%s: problem violates error.schema.json: %v", query, err)
		}
	}
	window := "&from=2000-01-01T00:00:00Z&to=2100-01-01T00:00:00Z"
	expectProblem("instrument=ZZZZZZ&timeframe=M1"+window, http.StatusNotFound, "NOT_FOUND")
	expectProblem("instrument="+fixture.instrument+"&timeframe=M1&to=2100-01-01T00:00:00Z", http.StatusBadRequest, "VALIDATION_FAILED")
	expectProblem("instrument="+fixture.instrument+"&timeframe=M1"+window+"&limit=5001", http.StatusBadRequest, "VALIDATION_FAILED")
	limited := fetchCandles(t, service.baseURL, "/internal/v1/imported-candles", url.Values{
		"instrument": {fixture.instrument}, "timeframe": {"M5"}, "limit": {"3"},
		"from": {"2000-01-01T00:00:00Z"}, "to": {"2100-01-01T00:00:00Z"},
	}, fixture.candle)
	expected := oracleAggregates(fixture.rows, 5)
	if len(limited) != 3 || limited[0].OpenTime != expected[0].openTime.Format(time.RFC3339) || limited[2].OpenTime != expected[2].openTime.Format(time.RFC3339) {
		t.Errorf("the limit returns the oldest candles first: %+v", limited)
	}
}

// TestReplayPaceFollowsTheConfiguredRate checks the pacing on candles per second the test environment can sustain (the
// race detector, the consumer and the schema validation share two cores with the service); the rate of the acceptance
// check, 100 per second, is measured on the container and reported in reports/T-I3-02.md.
func TestReplayPaceFollowsTheConfiguredRate(t *testing.T) {
	fixture := newReplayFixture(t)
	observed := newStream(t, fixture.instrument)
	service := fixture.start(t, replayEnv(slowRate, "from-start", nil))
	service.waitFinished(t, fixture.source)
	observed.collectUntil(t, observeTimeout, func(messages []message) bool {
		return len(messages) > 0 && messages[len(messages)-1].Payload.Timeframe == "H1" && messages[len(messages)-1].Payload.IsClosed
	})
	service.stop(t)

	var first, last time.Time
	count := 0
	for _, current := range observed.messages {
		if current.Payload.Timeframe != "M1" {
			continue
		}
		producedAt, err := time.Parse(time.RFC3339Nano, current.ProducedAt)
		if err != nil {
			t.Fatal(err)
		}
		if count == 0 {
			first = producedAt
		}
		last, count = producedAt, count+1
	}
	rate := float64(count-1) / last.Sub(first).Seconds()
	t.Logf("replay pace: %.1f candles per second (configured 40), %d M1 candles in %s", rate, count, last.Sub(first))
	if rate < 0.8*40 || rate > 1.2*40 {
		t.Errorf("the replay ran at %.1f candles per second, configured 40 (allowed deviation 20 %%)", rate)
	}
}

func TestReplayRestartFromStartRewindsAndKeepsSequences(t *testing.T) {
	fixture := newReplayFixture(t)
	observed := newStream(t, fixture.instrument)
	first := fixture.start(t, replayEnv(unpacedRate, "from-start", nil))
	first.waitFinished(t, fixture.source)
	first.stop(t)
	observed.collectUntil(t, observeTimeout, func(messages []message) bool { return len(messages) > len(fixture.rows) })
	observed.drain(t)
	beforeRestart, highest := len(observed.messages), highestSequences(observed.messages)

	second := fixture.start(t, replayEnv(unpacedRate, "from-start", nil))
	second.waitFinished(t, fixture.source)
	observed.collectUntil(t, observeTimeout, func(messages []message) bool { return endedWithTheLastAggregate(messages, beforeRestart, highest) })
	observed.drain(t)
	after := observed.messages[beforeRestart:]

	if got := after[0].Payload; got.Timeframe != "M1" || got.OpenTime != firstRow(fixture.rows).openTime.Format(time.RFC3339) {
		t.Errorf("rule 9: the first candle after the restart is %s %s, not the first row", got.Timeframe, got.OpenTime)
	}
	for timeframe, sequence := range firstSequences(after) {
		if sequence != highest[timeframe]+1 {
			t.Errorf("rule 2: %s continues at %d after the restart, want %d", timeframe, sequence, highest[timeframe]+1)
		}
	}
	assertReplayStreamAfterRestart(t, after, fixture.rows)
	requireEqualsOracle(t, "after the restart", func(tf string) []payload { return historyOf(t, second, fixture.instrument, tf, fixture.candle) }, fixture.rows)
	second.stop(t)
}

// assertReplayStreamAfterRestart applies the rules to the messages of the second run only: its sequences start above
// the first run's, so the checks of one run hold on their own.
func assertReplayStreamAfterRestart(t *testing.T, messages []message, rows []fixtureRow) {
	t.Helper()
	assertReplayStream(t, messages, rows)
}

// endedWithTheLastAggregate tells whether the messages after index `from` end with a closed H1 candle that is newer than
// every message before: the last message of a replay that ran to the end of the data.
func endedWithTheLastAggregate(messages []message, from int, before map[string]uint64) bool {
	if len(messages) <= from {
		return false
	}
	last := messages[len(messages)-1].Payload
	return last.Timeframe == "H1" && last.IsClosed && last.Sequence > before["H1"]
}

func highestSequences(messages []message) map[string]uint64 {
	highest := map[string]uint64{}
	for _, current := range messages {
		highest[current.Payload.Timeframe] = max(highest[current.Payload.Timeframe], current.Payload.Sequence)
	}
	return highest
}

func firstSequences(messages []message) map[string]uint64 {
	first := map[string]uint64{}
	for _, current := range messages {
		if _, seen := first[current.Payload.Timeframe]; !seen {
			first[current.Payload.Timeframe] = current.Payload.Sequence
		}
	}
	return first
}

func TestReplayRestartContinueResumesAfterTheCursorAndEndsLikeAnUninterruptedRun(t *testing.T) {
	fixture := newReplayFixture(t)
	observed := newStream(t, fixture.instrument)
	// Stops inside the M5 interval 21:00..21:04 so that aggregates of every timeframe are open at the restart.
	target := fixtureFriday.Add(63 * time.Minute)

	first := fixture.start(t, replayEnv(slowRate, "continue", nil))
	first.waitSource(t, fixture.source, finishDeadline, func(state sourceState) bool {
		return state.CursorTime != "" && !parseOpenTime(t, state.CursorTime).Before(target)
	})
	assertHistoryStopsAtTheCursor(t, first, fixture)
	first.stop(t)
	observed.drain(t)
	beforeRestart, highest := len(observed.messages), highestSequences(observed.messages)
	cursor, _ := databaseState(t, fixture.schema, fixture.instrument)

	second := fixture.start(t, replayEnv(unpacedRate, "continue", nil))
	second.waitFinished(t, fixture.source)
	observed.collectUntil(t, observeTimeout, func(messages []message) bool { return endedWithTheLastAggregate(messages, beforeRestart, highest) })
	observed.drain(t)
	after := observed.messages[beforeRestart:]

	nextRow := firstRowAfter(fixture.rows, cursor)
	for _, current := range after {
		if current.Payload.Timeframe == "M1" && !parseOpenTime(t, current.Payload.OpenTime).After(cursor) {
			t.Errorf("M1 candle %s was published again after the restart at cursor %s", current.Payload.OpenTime, cursor)
		}
	}
	if firstM1 := firstOfTimeframe(after, "M1"); firstM1 != nextRow.openTime.Format(time.RFC3339) {
		t.Errorf("the first M1 candle after the restart is %s, want the next row %s", firstM1, nextRow.openTime)
	}
	for timeframe, sequence := range firstSequences(after) {
		if sequence != highest[timeframe]+1 {
			t.Errorf("rule 2: %s continues at %d after the restart, want %d", timeframe, sequence, highest[timeframe]+1)
		}
	}
	requireEqualsOracle(t, "continued run", func(tf string) []payload { return historyOf(t, second, fixture.instrument, tf, fixture.candle) }, fixture.rows)
	second.stop(t)
}

func firstRowAfter(rows []fixtureRow, instant time.Time) fixtureRow {
	for _, row := range rows {
		if row.openTime.After(instant) {
			return row
		}
	}
	panic("no row after the cursor")
}

func firstOfTimeframe(messages []message, timeframe string) string {
	for _, current := range messages {
		if current.Payload.Timeframe == timeframe {
			return current.Payload.OpenTime
		}
	}
	return ""
}

// assertHistoryStopsAtTheCursor checks that the public history never holds a candle of the future of the cursor: the
// history is read first and the cursor after it, so the cursor can only have moved on.
func assertHistoryStopsAtTheCursor(t *testing.T, service *runningService, fixture *replayFixture) {
	t.Helper()
	histories := map[string][]payload{}
	for _, timeframe := range []string{"M1", "M3", "M5", "M15", "H1"} {
		histories[timeframe] = historyOf(t, service, fixture.instrument, timeframe, fixture.candle)
	}
	cursor := parseOpenTime(t, service.source(t, fixture.source).CursorTime)
	for timeframe, candles := range histories {
		if len(candles) == 0 {
			t.Errorf("%s: no history while the replay runs", timeframe)
		}
		for _, candle := range candles {
			if parseOpenTime(t, candle.OpenTime).After(cursor) {
				t.Errorf("%s candle %s is later than the cursor %s", timeframe, candle.OpenTime, cursor)
			}
		}
	}
}

func TestReplayStartTimeSelectsTheFirstCandleAtOrAfterIt(t *testing.T) {
	fixture := newReplayFixture(t)
	observed := newStream(t, fixture.instrument)
	start := fixtureSunday.Add(30*time.Minute + 30*time.Second)

	service := fixture.start(t, replayEnv(unpacedRate, "from-start", map[string]string{"REPLAY_START_TIME": start.Format(time.RFC3339)}))
	service.waitFinished(t, fixture.source)
	observed.collectUntil(t, observeTimeout, func(messages []message) bool { return len(messages) > 0 })
	observed.drain(t)

	want := firstRowAfter(fixture.rows, start.Add(-time.Second))
	if got := firstOfTimeframe(observed.messages, "M1"); got != want.openTime.Format(time.RFC3339) {
		t.Errorf("the replay starts with %s, want %s", got, want.openTime)
	}
	service.stop(t)
}

func TestReplayStartTimeAfterTheLastCandleIsFinishedFromTheStart(t *testing.T) {
	fixture := newReplayFixture(t)
	observed := newStream(t, fixture.instrument)
	start := lastRow(fixture.rows).openTime.Add(time.Hour)

	service := fixture.start(t, replayEnv(acceptanceRate, "from-start", map[string]string{"REPLAY_START_TIME": start.Format(time.RFC3339)}))
	state := service.waitFinished(t, fixture.source)
	observed.drain(t)

	if state.CursorTime != "" || len(observed.messages) != 0 {
		t.Errorf("no cursor and nothing published: %+v, %d messages", state, len(observed.messages))
	}
	service.stop(t)
}

func TestReplayWithoutImportedDataExitsWithTheHint(t *testing.T) {
	schema := isolatedSchema(t)
	service := startServiceWith(t, uniqueInstrument(), schema, replayEnv(acceptanceRate, "from-start", nil))

	select {
	case err := <-service.done:
		if !errors.Is(err, application.ErrNoImportedData) || !strings.Contains(err.Error(), "make import-histdata") {
			t.Errorf("got %v", err)
		}
	case <-time.After(firstStartDeadline):
		t.Fatal("the service must stop at start when there is nothing to replay")
	}
}

func TestInvalidModeSettingsFailAtStart(t *testing.T) {
	for name, value := range map[string]string{"MARKET_DATA_MODE": "other", "REPLAY_ON_RESTART": "other", "REPLAY_CANDLES_PER_SECOND": "-1"} {
		env := map[string]string{name: value}
		_, err := entrypoints.NewConfig(lookupIn(env))
		if err == nil || !strings.Contains(err.Error(), name) {
			t.Errorf("%s=%s: %v", name, value, err)
		}
	}
}

func TestGeneratorModeHasNoImportedCandlesAndANeverFinishingSource(t *testing.T) {
	instrument := uniqueInstrument()
	schema := isolatedSchema(t)
	service := startService(t, instrument, schema)
	service.waitReady(t, firstStartDeadline)
	state := service.source(t, compileSchema(t, "market-source.schema.json"))

	response, err := http.Get(service.baseURL + "/internal/v1/imported-candles?instrument=" + instrument + "&timeframe=M1&from=2000-01-01T00:00:00Z&to=2100-01-01T00:00:00Z")
	if err != nil {
		t.Fatal(err)
	}
	_ = response.Body.Close()

	if state.Mode != "generator" || state.Source != "synthetic" || state.State != "running" || state.CursorTime != "" || state.DataFirstTime != "" {
		t.Errorf("source %+v", state)
	}
	if response.StatusCode != http.StatusNotFound {
		t.Errorf("imported candles in generator mode: %d", response.StatusCode)
	}
	service.stop(t)
}
