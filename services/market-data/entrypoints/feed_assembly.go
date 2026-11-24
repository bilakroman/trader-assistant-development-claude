package entrypoints

import (
	"fmt"
	"log/slog"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

// feedAssembly builds the feed and its start-up for the configured mode: the only place that tells the generator from
// the replay. Everything after it - the ingestion loop, the stores, the endpoints - is the same for both.
type feedAssembly struct {
	config   Config
	served   domain.ServedStreams
	store    *adapters.PostgresCandleStore
	imported *adapters.PostgresImportedCandles
	clock    application.Clock
	counters *application.SequenceCounters
	status   *application.SourceStatus
	backfill *application.AggregateBackfill
	logger   *slog.Logger
}

func (a *feedAssembly) build() (application.CandleFeed, application.FeedStartup, error) {
	if a.config.Mode.IsReplay() {
		return a.replay()
	}
	return a.generator()
}

func (a *feedAssembly) replay() (application.CandleFeed, application.FeedStartup, error) {
	feed := adapters.NewReplayFeed(a.imported, a.served.Instrument(), a.config.ReplayRate, a.clock)
	startup := application.NewReplayStartup(a.imported, a.store, a.served, a.counters, a.status, a.backfill,
		a.config.RestartPolicy, a.config.ReplayStartTime, a.logger)
	return feed, startup, nil
}

func (a *feedAssembly) generator() (application.CandleFeed, application.FeedStartup, error) {
	baseTimeframe := a.served.Timeframes()[0]
	timeline, err := domain.NewTimeline(a.config.StartTime, baseTimeframe)
	if err != nil {
		return nil, nil, fmt.Errorf("config: %w", err)
	}
	generator, err := domain.NewGenerator(a.config.Seed, a.served.Instrument(), baseTimeframe, timeline, a.config.UpdatesPerCandle)
	if err != nil {
		return nil, nil, fmt.Errorf("config: %w", err)
	}
	feed, err := adapters.NewGeneratorFeed(generator, a.config.HistoryCandles, a.config.CandleInterval, a.clock)
	if err != nil {
		return nil, nil, fmt.Errorf("config: %w", err)
	}
	loader, err := application.NewHistoryLoader(feed, a.store, a.served, a.counters, a.backfill, a.logger)
	if err != nil {
		return nil, nil, err
	}
	return feed, loader, nil
}
