package application

import (
	"context"
	"errors"
	"testing"
	"trader-assistant/market-data/domain"
)

func TestLoadHistoryStoresWithSequenceAndDoesNotPublish(t *testing.T) {
	store, publisher := &recordingStore{}, &recordingPublisher{}
	provider := &fakeProvider{history: []domain.Candle{testCandle(t, 0, true), testCandle(t, 1, true)}}
	ingestor := NewCandleIngestor(provider, store, publisher, testLogger())
	if ingestor.HistoryLoaded() {
		t.Fatal("not loaded yet")
	}
	if err := ingestor.LoadHistory(); err != nil {
		t.Fatal(err)
	}
	if !ingestor.HistoryLoaded() || len(store.appends) != 2 || len(publisher.published) != 0 {
		t.Fatalf("loaded=%v stored=%d published=%d", ingestor.HistoryLoaded(), len(store.appends), len(publisher.published))
	}
	if store.appends[0].Sequence() != 1 || store.appends[1].Sequence() != 2 {
		t.Error("sequence must start at 1 and grow by 1")
	}
}

func TestLoadHistoryReportsProviderError(t *testing.T) {
	ingestor := NewCandleIngestor(&fakeProvider{err: errBroker}, &recordingStore{}, &recordingPublisher{}, testLogger())
	if err := ingestor.LoadHistory(); !errors.Is(err, errBroker) || ingestor.HistoryLoaded() {
		t.Errorf("got %v loaded=%v", err, ingestor.HistoryLoaded())
	}
}

func TestRunRequiresHistory(t *testing.T) {
	ingestor := NewCandleIngestor(&fakeProvider{}, &recordingStore{}, &recordingPublisher{}, testLogger())
	if err := ingestor.Run(context.Background()); !errors.Is(err, ErrHistoryNotLoaded) {
		t.Errorf("got %v", err)
	}
}

func TestRunStoresThenPublishesWithContinuingSequence(t *testing.T) {
	var events []string
	store, publisher := &recordingStore{events: &events}, &recordingPublisher{events: &events}
	provider := &fakeProvider{
		history: []domain.Candle{testCandle(t, 0, true)},
		live:    []domain.Candle{testCandle(t, 1, false), testCandle(t, 1, true), testCandle(t, 2, false)},
	}
	ingestor := NewCandleIngestor(provider, store, publisher, testLogger())
	if err := ingestor.LoadHistory(); err != nil {
		t.Fatal(err)
	}
	events = nil
	if err := ingestor.Run(context.Background()); err != nil {
		t.Fatal(err)
	}
	want := []string{"store", "publish", "store", "publish", "store", "publish"}
	if len(events) != len(want) {
		t.Fatalf("events %v", events)
	}
	for i := range want {
		if events[i] != want[i] {
			t.Fatalf("events %v", events)
		}
	}
	for i, candle := range publisher.published {
		if candle.Sequence() != uint64(i+2) {
			t.Errorf("published %d has sequence %d", i, candle.Sequence())
		}
	}
}

func TestRunContinuesAfterPublishFailure(t *testing.T) {
	store, publisher := &recordingStore{}, &recordingPublisher{err: errBroker}
	provider := &fakeProvider{live: []domain.Candle{testCandle(t, 1, true), testCandle(t, 2, true)}}
	ingestor := NewCandleIngestor(provider, store, publisher, testLogger())
	_ = ingestor.LoadHistory()
	if err := ingestor.Run(context.Background()); err != nil {
		t.Fatal(err)
	}
	if len(store.appends) != 2 || len(publisher.published) != 2 {
		t.Errorf("stored=%d published=%d", len(store.appends), len(publisher.published))
	}
}
