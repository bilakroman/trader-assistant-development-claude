package adapters

import (
	"context"
	"io"
	"log/slog"
	"testing"
	"time"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

type startAt struct{ next time.Time }

func (s startAt) Load(context.Context) (time.Time, error) { return s.next, nil }

type noMetrics struct{}

func (noMetrics) CandlePublished(domain.Timeframe) {}
func (noMetrics) StoreFailed()                     {}
func (noMetrics) BaseCandleClosed(time.Time)       {}
func (noMetrics) DataFinished()                    {}

// pausingPublisher holds its first request until the test has asked for a pause.
type pausingPublisher struct {
	entered chan struct{}
	release chan struct{}
	minutes int
}

func (p *pausingPublisher) Publish(context.Context, domain.Candle) error { return nil }

func (p *pausingPublisher) PublishAll(_ context.Context, candles []domain.Candle) error {
	select {
	case p.entered <- struct{}{}:
	default:
	}
	<-p.release
	for _, candle := range candles {
		if candle.Timeframe().String() == "M1" {
			p.minutes++
		}
	}
	return nil
}

func TestRule10ThePaceCountsFromTheResumeSoThatNothingBursts(t *testing.T) {
	const candles, perSecond = 120, 5
	clock := &fakeClock{now: time.Date(2026, 6, 1, 0, 0, 0, 0, time.UTC)}
	instrument, _ := domain.NewInstrument("EURUSD")
	m1, _ := domain.NewTimeframe("M1")
	served, err := domain.NewServedStreams(instrument, []domain.Timeframe{m1})
	if err != nil {
		t.Fatal(err)
	}
	mode, _ := domain.NewMarketMode("replay")
	status := application.NewSourceStatus(mode, instrument)
	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	control := application.NewReplayControl(status, logger)
	publisher := &pausingPublisher{entered: make(chan struct{}, 1), release: make(chan struct{})}
	feed := newReplayFeed(t, &memoryImported{candles: importedMinutes(t, candles)}, perSecond, clock)
	ingestor, err := application.NewCandleIngestor(feed, startAt{replayStart}, NewMemoryCandleStore(), publisher,
		application.NewSequenceCounters(), noMetrics{}, served, status, control, logger)
	if err != nil {
		t.Fatal(err)
	}
	if err := ingestor.Prepare(context.Background()); err != nil {
		t.Fatal(err)
	}
	done := make(chan error, 1)
	go func() { done <- ingestor.Run(context.Background()) }()
	<-publisher.entered
	paused := make(chan error, 1)
	go func() {
		_, err := control.Pause("id")
		paused <- err
	}()
	for status.Snapshot().State != "paused" {
		select {
		case publisher.release <- struct{}{}:
		case <-time.After(time.Millisecond):
		}
	}
	if err := <-paused; err != nil {
		t.Fatal(err)
	}
	publishedAtPause, waitsAtPause := publisher.minutes, len(clock.Waits())

	clock.Advance(time.Hour)
	close(publisher.release)
	if _, err := control.Resume("id"); err != nil {
		t.Fatal(err)
	}
	if err := <-done; err != nil {
		t.Fatal(err)
	}

	waits := clock.Waits()[waitsAtPause:]
	remaining := candles - publishedAtPause
	if publisher.minutes != candles || remaining == 0 || len(waits) != remaining-1 {
		t.Fatalf("published %d of %d, %d waits for the %d candles left", publisher.minutes, candles, len(waits), remaining)
	}
	for _, wait := range waits {
		if wait != time.Second/perSecond {
			t.Fatalf("after the resume each candle but the first is due %s after the one before: %v", time.Second/perSecond, waits)
		}
	}
}
