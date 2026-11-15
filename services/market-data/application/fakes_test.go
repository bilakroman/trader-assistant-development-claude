package application

import (
	"context"
	"errors"
	"io"
	"log/slog"
	"sync"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

func testLogger() *slog.Logger { return slog.New(slog.NewTextHandler(io.Discard, nil)) }

func testCandle(t *testing.T, minute int, closed bool) domain.Candle {
	t.Helper()
	instrument, _ := domain.NewInstrument("EURUSD")
	timeframe, _ := domain.NewTimeframe("M1")
	price, _ := domain.NewPrice(108000)
	candle, err := domain.NewCandle(domain.CandleParts{
		Instrument: instrument, Timeframe: timeframe,
		OpenTime: time.Date(2026, 1, 5, 0, minute, 0, 0, time.UTC),
		Open:     price, High: price, Low: price, Close: price, Closed: closed, Source: domain.SourceSynthetic,
	})
	if err != nil {
		t.Fatal(err)
	}
	return candle
}

type fakeProvider struct {
	history []domain.Candle
	live    []domain.Candle
	err     error
}

func (p *fakeProvider) History() ([]domain.Candle, error) { return p.history, p.err }

func (p *fakeProvider) Live(context.Context) <-chan domain.Candle {
	out := make(chan domain.Candle, len(p.live))
	for _, candle := range p.live {
		out <- candle
	}
	close(out)
	return out
}

type recordingStore struct {
	mutex   sync.Mutex
	appends []domain.Candle
	result  []domain.Candle
	events  *[]string
}

func (s *recordingStore) Append(candle domain.Candle) {
	s.mutex.Lock()
	defer s.mutex.Unlock()
	s.appends = append(s.appends, candle)
	if s.events != nil {
		*s.events = append(*s.events, "store")
	}
}

func (s *recordingStore) Query(CandleQuery) []domain.Candle { return s.result }

type recordingPublisher struct {
	published []domain.Candle
	err       error
	events    *[]string
}

func (p *recordingPublisher) Publish(_ context.Context, candle domain.Candle) error {
	p.published = append(p.published, candle)
	if p.events != nil {
		*p.events = append(*p.events, "publish")
	}
	return p.err
}

type fakePing struct{ err error }

func (p fakePing) Ping(context.Context) error { return p.err }

type fakeHistoryState struct{ loaded bool }

func (s fakeHistoryState) HistoryLoaded() bool { return s.loaded }

var errBroker = errors.New("broker down")
