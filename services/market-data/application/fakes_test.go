package application

import (
	"context"
	"errors"
	"io"
	"log/slog"
	"sort"
	"sync"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

var testStart = time.Date(2026, 1, 5, 0, 0, 0, 0, time.UTC)

func testLogger() *slog.Logger { return slog.New(slog.NewTextHandler(io.Discard, nil)) }

func testTimeframe(t *testing.T, code string) domain.Timeframe {
	t.Helper()
	timeframe, err := domain.NewTimeframe(code)
	if err != nil {
		t.Fatal(err)
	}
	return timeframe
}

func testServed(t *testing.T, codes ...string) domain.ServedStreams {
	t.Helper()
	instrument, _ := domain.NewInstrument("EURUSD")
	var timeframes []domain.Timeframe
	for _, code := range codes {
		timeframes = append(timeframes, testTimeframe(t, code))
	}
	served, err := domain.NewServedStreams(instrument, timeframes)
	if err != nil {
		t.Fatal(err)
	}
	return served
}

// testCandle builds an M1 candle `minute` minutes after testStart; its price rises with the minute so that
// aggregates are distinguishable.
func testCandle(t *testing.T, minute int, closed bool) domain.Candle {
	t.Helper()
	instrument, _ := domain.NewInstrument("EURUSD")
	open, _ := domain.NewPrice(108000 + int64(minute))
	high, _ := domain.NewPrice(108010 + int64(minute))
	low, _ := domain.NewPrice(107990 + int64(minute))
	closePrice, _ := domain.NewPrice(108001 + int64(minute))
	candle, err := domain.NewCandle(domain.CandleParts{
		Instrument: instrument, Timeframe: testTimeframe(t, "M1"),
		OpenTime: testStart.Add(time.Duration(minute) * time.Minute),
		Open:     open, High: high, Low: low, Close: closePrice, Closed: closed, Source: domain.SourceSynthetic,
	})
	if err != nil {
		t.Fatal(err)
	}
	return candle
}

func testKey(t *testing.T, code string) domain.StreamKey {
	instrument, _ := domain.NewInstrument("EURUSD")
	return domain.NewStreamKey(instrument, testTimeframe(t, code))
}

// closedMinutes returns closed M1 candles for minutes [from, to).
func closedMinutes(t *testing.T, from, to int) []domain.Candle {
	t.Helper()
	var candles []domain.Candle
	for minute := from; minute < to; minute++ {
		candles = append(candles, testCandle(t, minute, true))
	}
	return candles
}

type fakeProvider struct {
	history  []domain.Candle
	live     []domain.Candle
	err      error
	liveFrom time.Time
}

func (p *fakeProvider) History() ([]domain.Candle, error) { return p.history, p.err }

func (p *fakeProvider) Live(_ context.Context, from time.Time) <-chan domain.Candle {
	p.liveFrom = from
	out := make(chan domain.Candle, len(p.live))
	for _, candle := range p.live {
		out <- candle
	}
	close(out)
	return out
}

// fakeStore follows the contract of CandleStore: a lower or equal sequence never replaces a stored version.
type fakeStore struct {
	mutex     sync.Mutex
	rows      map[domain.StreamKey]map[time.Time]domain.Candle
	saves     []domain.Candle
	batches   int
	events    *[]string
	saveError error
	readError error
}

func newFakeStore() *fakeStore {
	return &fakeStore{rows: make(map[domain.StreamKey]map[time.Time]domain.Candle)}
}

func (s *fakeStore) put(candle domain.Candle) {
	key := domain.NewStreamKey(candle.Instrument(), candle.Timeframe())
	if s.rows[key] == nil {
		s.rows[key] = make(map[time.Time]domain.Candle)
	}
	if stored, found := s.rows[key][candle.OpenTime()]; found && stored.Sequence() >= candle.Sequence() {
		return
	}
	s.rows[key][candle.OpenTime()] = candle
}

func (s *fakeStore) Save(_ context.Context, candle domain.Candle) error {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	if s.saveError != nil {
		return s.saveError
	}
	s.saves = append(s.saves, candle)
	s.put(candle)
	if s.events != nil {
		*s.events = append(*s.events, "store "+candle.Timeframe().String())
	}
	return nil
}

func (s *fakeStore) SaveAll(_ context.Context, candles []domain.Candle) error {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	if s.saveError != nil {
		return s.saveError
	}
	s.batches++
	for _, candle := range candles {
		s.put(candle)
	}
	return nil
}

func (s *fakeStore) Query(_ context.Context, query CandleQuery) ([]domain.Candle, error) {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	if s.readError != nil {
		return nil, s.readError
	}
	var matches []domain.Candle
	for _, candle := range s.rows[query.Key()] {
		if query.Contains(candle.OpenTime()) {
			matches = append(matches, candle)
		}
	}
	sort.Slice(matches, func(a, b int) bool { return matches[a].OpenTime().Before(matches[b].OpenTime()) })
	if len(matches) > query.Limit() {
		matches = matches[len(matches)-query.Limit():]
	}
	return matches, nil
}

func (s *fakeStore) MaxSequence(_ context.Context, key domain.StreamKey) (uint64, error) {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	if s.readError != nil {
		return 0, s.readError
	}
	var highest uint64
	for _, candle := range s.rows[key] {
		highest = max(highest, candle.Sequence())
	}
	return highest, nil
}

func (s *fakeStore) LatestClosedOpenTime(_ context.Context, key domain.StreamKey) (time.Time, bool, error) {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	if s.readError != nil {
		return time.Time{}, false, s.readError
	}
	var latest time.Time
	found := false
	for _, candle := range s.rows[key] {
		if candle.IsClosed() && (!found || candle.OpenTime().After(latest)) {
			latest, found = candle.OpenTime(), true
		}
	}
	return latest, found, nil
}

func (s *fakeStore) stored(key domain.StreamKey) []domain.Candle {
	var candles []domain.Candle
	for _, candle := range s.rows[key] {
		candles = append(candles, candle)
	}
	sort.Slice(candles, func(a, b int) bool { return candles[a].OpenTime().Before(candles[b].OpenTime()) })
	return candles
}

type recordingPublisher struct {
	published []domain.Candle
	err       error
	events    *[]string
}

func (p *recordingPublisher) Publish(_ context.Context, candle domain.Candle) error {
	p.published = append(p.published, candle)
	if p.events != nil {
		*p.events = append(*p.events, "publish "+candle.Timeframe().String())
	}
	return p.err
}

type recordingMetrics struct {
	published map[string]int
	failures  int
	closed    int
}

func newRecordingMetrics() *recordingMetrics {
	return &recordingMetrics{published: make(map[string]int)}
}

func (m *recordingMetrics) CandlePublished(timeframe domain.Timeframe) {
	m.published[timeframe.String()]++
}
func (m *recordingMetrics) StoreFailed()      { m.failures++ }
func (m *recordingMetrics) BaseCandleClosed() { m.closed++ }

type fakePing struct{ err error }

func (p fakePing) Ping(context.Context) error { return p.err }

type fakeHistoryState struct{ loaded bool }

func (s fakeHistoryState) HistoryLoaded() bool { return s.loaded }

var errBroker = errors.New("broker down")
