package entrypoints

import (
	"context"
	"errors"
	"fmt"
	"log/slog"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

// importSource is the source the pool of the import is opened for; the import touches imported_candles only.
const importSource = domain.SourceHistdata

// ErrFilesFailed means at least one file was not imported; the run itself completed.
var ErrFilesFailed = errors.New("some files were not imported")

// ImportService wires the import command and runs it once.
type ImportService struct {
	config   ImportConfig
	store    *adapters.PostgresCandleStore
	migrator *adapters.PostgresMigrator
	usecase  *application.HistdataImport
	logger   *slog.Logger
}

// NewImportService builds the collaborators; the directory must exist and the database is not contacted yet.
func NewImportService(config ImportConfig, logger *slog.Logger) (*ImportService, error) {
	directory, err := adapters.NewHistdataDirectory(config.HistdataPath)
	if err != nil {
		return nil, err
	}
	settings, err := adapters.NewPostgresSettings(config.DatabaseHost, config.DatabaseName, config.DatabaseUser, config.DatabasePasswordFile, config.DatabaseSchema)
	if err != nil {
		return nil, err
	}
	store, err := adapters.NewPostgresCandleStore(context.Background(), settings, importSource)
	if err != nil {
		return nil, err
	}
	usecase := application.NewHistdataImport(directory, adapters.NewPostgresImportStore(store),
		adapters.NewMarketDataSourceClient(config.MarketDataURL), logger)
	return &ImportService{config: config, store: store, migrator: adapters.NewPostgresMigrator(store), usecase: usecase, logger: logger}, nil
}

// Run applies the migrations, imports the files and logs one line per file and a final line with the totals.
// It returns ErrFilesFailed when a file failed.
func (s *ImportService) Run(ctx context.Context) error {
	defer s.store.Close()
	if err := s.migrator.Apply(ctx); err != nil {
		return err
	}
	report, err := s.usecase.Run(ctx, application.ImportOptions{Instruments: s.config.Instruments, Replace: s.config.Replace})
	totals := report.Totals()
	s.logger.Info("import finished", "files", len(report.Results), "files_failed", report.Failed(), "rows", totals.Rows,
		"inserted", totals.Inserted, "updated", totals.Updated, "unchanged", totals.Unchanged)
	if err != nil {
		return fmt.Errorf("import: %w", err)
	}
	if report.Failed() > 0 {
		return ErrFilesFailed
	}
	return nil
}
