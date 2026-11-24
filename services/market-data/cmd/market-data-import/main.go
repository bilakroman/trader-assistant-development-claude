// Command market-data-import loads the owner's CSV files into the imported_candles table, idempotently.
package main

import (
	"context"
	"errors"
	"os"
	"os/signal"
	"syscall"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/entrypoints"
)

const serviceName = "market-data-import"

func main() {
	config, err := entrypoints.NewImportConfig(os.LookupEnv, os.Args[1:])
	logger := adapters.NewJSONLogger(os.Stdout, config.LogLevel, serviceName)
	if err != nil {
		logger.Error("invalid configuration", "error", err.Error())
		os.Exit(1)
	}
	service, err := entrypoints.NewImportService(config, logger)
	if err != nil {
		logger.Error("cannot start the import", "error", err.Error())
		os.Exit(1)
	}
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM, syscall.SIGINT)
	err = service.Run(ctx)
	stop()
	if errors.Is(err, entrypoints.ErrFilesFailed) {
		logger.Error("import failed: see the file errors above")
		os.Exit(1)
	}
	if err != nil {
		logger.Error("import failed", "error", err.Error())
		os.Exit(1)
	}
}
