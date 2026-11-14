package application

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"sync/atomic"
	"time"

	"trader-assistant/market-data/domain"
)

const publishTimeout = 5 * time.Second

// ErrHistoryNotLoaded is returned when Run is called before LoadHistory.
var ErrHistoryNotLoaded = errors.New("history is not loaded")

// CandleIngestor moves candle versions from the provider into the store and the stream.
// It owns the sequence counter: 1 for the first stored version, +1 for each next one.
type CandleIngestor struct {
	provider  MarketDataProvider
	store     CandleStore
	publisher CandlePublisher
	logger    *slog.Logger
	sequence  uint64
	loaded    atomic.Bool
}

// NewCandleIngestor wires the ingestor.
func NewCandleIngestor(provider MarketDataProvider, store CandleStore, publisher CandlePublisher, logger *slog.Logger) *CandleIngestor {
	return &CandleIngestor{provider: provider, store: store, publisher: publisher, logger: logger}
}

// LoadHistory stores the provider's history without publishing it.
func (i *CandleIngestor) LoadHistory() error {
	history, err := i.provider.History()
	if err != nil {
		return fmt.Errorf("load history: %w", err)
	}
	for _, candle := range history {
		i.sequence++
		versioned, err := candle.WithSequence(i.sequence)
		if err != nil {
			return fmt.Errorf("load history: %w", err)
		}
		i.store.Append(versioned)
	}
	i.loaded.Store(true)
	i.logger.Info("history loaded", "candles", len(history))
	return nil
}

// HistoryLoaded tells whether LoadHistory has completed.
func (i *CandleIngestor) HistoryLoaded() bool {
	return i.loaded.Load()
}

// Run stores and then publishes every live version until the provider stops.
func (i *CandleIngestor) Run(ctx context.Context) error {
	if !i.loaded.Load() {
		return ErrHistoryNotLoaded
	}
	for candle := range i.provider.Live(ctx) {
		i.sequence++
		versioned, err := candle.WithSequence(i.sequence)
		if err != nil {
			return fmt.Errorf("sequence candle: %w", err)
		}
		i.store.Append(versioned)
		i.publish(ctx, versioned)
	}
	return nil
}

func (i *CandleIngestor) publish(ctx context.Context, candle domain.Candle) {
	// A publish failure must not stop the feed; the version is already stored.
	publishCtx, cancel := context.WithTimeout(ctx, publishTimeout)
	defer cancel()
	if err := i.publisher.Publish(publishCtx, candle); err != nil {
		i.logger.Error("publish failed", "error", err.Error(), "sequence", candle.Sequence())
		return
	}
	if candle.IsClosed() {
		i.logger.Info("candle closed", "open_time", candle.OpenTime().Format(OpenTimeLayout), "sequence", candle.Sequence())
	}
}
