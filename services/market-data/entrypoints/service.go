package entrypoints

import (
	"context"
	"errors"
	"fmt"
	"log/slog"
	"net"
	"net/http"
	"strings"
	"time"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

const (
	shutdownTimeout   = 5 * time.Second
	readHeaderTimeout = 5 * time.Second
)

// Service wires the layers together and runs the process.
type Service struct {
	ingestor  *application.CandleIngestor
	publisher *adapters.KafkaCandlePublisher
	store     *adapters.PostgresCandleStore
	migrator  *adapters.PostgresMigrator
	handler   http.Handler
	logger    *slog.Logger
}

// NewService builds every collaborator from the configuration. Nothing connects yet except the Kafka client.
func NewService(config Config, logger *slog.Logger) (*Service, error) {
	served, err := newServedStreams(config)
	if err != nil {
		return nil, err
	}
	baseTimeframe := served.Timeframes()[0]
	timeline, err := domain.NewTimeline(config.StartTime, baseTimeframe)
	if err != nil {
		return nil, fmt.Errorf("config: %w", err)
	}
	generator, err := domain.NewGenerator(config.Seed, served.Instrument(), baseTimeframe, timeline, config.UpdatesPerCandle)
	if err != nil {
		return nil, fmt.Errorf("config: %w", err)
	}
	clock := adapters.NewSystemClock()
	provider, err := adapters.NewSyntheticProvider(generator, config.HistoryCandles, config.CandleInterval, clock)
	if err != nil {
		return nil, fmt.Errorf("config: %w", err)
	}
	settings, err := adapters.NewPostgresSettings(config.DatabaseHost, config.DatabaseName, config.DatabaseUser, config.DatabasePasswordFile, config.DatabaseSchema)
	if err != nil {
		return nil, err
	}
	store, err := adapters.NewPostgresCandleStore(context.Background(), settings)
	if err != nil {
		return nil, err
	}
	metrics, err := adapters.NewPrometheusMetrics(clock, served.Timeframes())
	if err != nil {
		return nil, fmt.Errorf("metrics: %w", err)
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
	counters := application.NewSequenceCounters()
	loader, err := application.NewHistoryLoader(provider, store, served, counters, logger)
	if err != nil {
		return nil, err
	}
	ingestor, err := application.NewCandleIngestor(provider, loader, store, publisher, counters, metrics, served, logger)
	if err != nil {
		return nil, err
	}
	problems := NewProblemWriter()
	handler := NewRouter(
		NewCandlesHandler(application.NewCandleHistory(store, served), problems),
		NewHealthHandler(application.NewReadiness(ingestor, store, publisher)),
		metrics.Handler(),
		problems,
		NewCorrelationMiddleware(ids, logger),
		NewRequestMetricsMiddleware(metrics),
	)
	return &Service{ingestor: ingestor, publisher: publisher, store: store, migrator: adapters.NewPostgresMigrator(store), handler: handler, logger: logger}, nil
}

func newServedStreams(config Config) (domain.ServedStreams, error) {
	instrument, err := domain.NewInstrument(config.Instrument)
	if err != nil {
		return domain.ServedStreams{}, fmt.Errorf("config: %w", err)
	}
	timeframes := make([]domain.Timeframe, 0, len(config.Timeframes))
	for _, code := range config.Timeframes {
		timeframe, err := domain.NewTimeframe(strings.TrimSpace(code))
		if err != nil {
			return domain.ServedStreams{}, fmt.Errorf("config: MARKET_TIMEFRAMES: %w", err)
		}
		timeframes = append(timeframes, timeframe)
	}
	return domain.NewServedStreams(instrument, timeframes)
}

// Run serves HTTP on listener and feeds candles until ctx ends, then shuts down gracefully.
func (s *Service) Run(ctx context.Context, listener net.Listener) error {
	defer s.publisher.Close()
	defer s.store.Close()
	if err := s.migrator.Apply(ctx); err != nil {
		return err
	}
	if err := s.ingestor.Prepare(ctx); err != nil {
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
