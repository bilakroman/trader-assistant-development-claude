package entrypoints

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net"
	"net/http"
	"time"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

const (
	shutdownTimeout   = 5 * time.Second
	readHeaderTimeout = 5 * time.Second
	timeframeCode     = "M1"
)

// Service wires the layers together and runs the process.
type Service struct {
	ingestor  *application.CandleIngestor
	publisher *adapters.KafkaCandlePublisher
	handler   http.Handler
	logger    *slog.Logger
}

// NewService builds every collaborator from the configuration.
func NewService(config Config, logger *slog.Logger) (*Service, error) {
	instrument, err := domain.NewInstrument(config.Instrument)
	if err != nil {
		return nil, fmt.Errorf("config: %w", err)
	}
	timeframe, err := domain.NewTimeframe(timeframeCode)
	if err != nil {
		return nil, err
	}
	timeline, err := domain.NewTimeline(config.StartTime, timeframe)
	if err != nil {
		return nil, fmt.Errorf("config: %w", err)
	}
	generator, err := domain.NewGenerator(config.Seed, instrument, timeframe, timeline, config.UpdatesPerCandle)
	if err != nil {
		return nil, fmt.Errorf("config: %w", err)
	}
	clock := adapters.NewSystemClock()
	provider, err := adapters.NewSyntheticProvider(generator, config.HistoryCandles, config.CandleInterval, clock)
	if err != nil {
		return nil, fmt.Errorf("config: %w", err)
	}
	store, err := adapters.NewMemoryCandleStore(config.HistoryCapacity)
	if err != nil {
		return nil, fmt.Errorf("config: %w", err)
	}
	ids := adapters.NewRandomUUIDs()
	credentials, err := adapters.NewKafkaCredentials(config.KafkaUsername, config.KafkaPasswordFile)
	if err != nil {
		return nil, err
	}
	publisher, err := adapters.NewKafkaCandlePublisher(config.KafkaBrokers, credentials, adapters.NewCandleMessageEncoder(clock, ids))
	if err != nil {
		return nil, err
	}
	ingestor := application.NewCandleIngestor(provider, store, publisher, logger)
	problems := NewProblemWriter()
	handler := NewRouter(
		NewCandlesHandler(application.NewCandleHistory(store), problems),
		NewHealthHandler(application.NewReadiness(ingestor, publisher)),
		problems,
		NewCorrelationMiddleware(ids, logger),
	)
	return &Service{ingestor: ingestor, publisher: publisher, handler: handler, logger: logger}, nil
}

// Run serves HTTP on listener and feeds candles until ctx ends, then shuts down gracefully.
func (s *Service) Run(ctx context.Context, listener net.Listener) error {
	defer s.publisher.Close()
	if err := s.ingestor.LoadHistory(); err != nil {
		return err
	}
	server := &http.Server{Handler: s.handler, ReadHeaderTimeout: readHeaderTimeout}
	serverErr := make(chan error, 1)
	go func() { serverErr <- server.Serve(listener) }()
	feedErr := make(chan error, 1)
	go func() { feedErr <- s.ingestor.Run(ctx) }()
	s.logger.Info("service started", "address", listener.Addr().String())

	select {
	case err := <-serverErr:
		return fmt.Errorf("http server: %w", err)
	case err := <-feedErr:
		if err != nil {
			return fmt.Errorf("ingest: %w", err)
		}
	case <-ctx.Done():
	}
	shutdownCtx, cancel := context.WithTimeout(context.Background(), shutdownTimeout)
	defer cancel()
	if err := server.Shutdown(shutdownCtx); err != nil && !errors.Is(err, http.ErrServerClosed) {
		return fmt.Errorf("shutdown: %w", err)
	}
	s.logger.Info("service stopped")
	return nil
}
