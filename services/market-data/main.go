// Command market-data serves candles, generated or replayed from imported CSV files, over REST and publishes them to Kafka.
package main

import (
	"context"
	"errors"
	"net"
	"os"
	"os/signal"
	"syscall"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/application"
	"trader-assistant/market-data/entrypoints"
)

const (
	serviceName = "market-data"
	// exitNoImportedData tells `make up` that the replay has nothing to replay (NC-I3-01).
	exitNoImportedData = 2
)

func main() {
	config, err := entrypoints.NewConfig(os.LookupEnv)
	logger := adapters.NewJSONLogger(os.Stdout, config.LogLevel, serviceName)
	if err != nil {
		logger.Error("invalid configuration", "error", err.Error())
		os.Exit(1)
	}
	service, err := entrypoints.NewService(config, logger)
	if err != nil {
		logger.Error("cannot build service", "error", err.Error())
		os.Exit(1)
	}
	listener, err := net.Listen("tcp", entrypoints.ListenAddress)
	if err != nil {
		logger.Error("cannot listen", "error", err.Error())
		os.Exit(1)
	}
	ctx, stop := signal.NotifyContext(context.Background(), syscall.SIGTERM, syscall.SIGINT)
	err = service.Run(ctx, listener)
	stop()
	if errors.Is(err, application.ErrNoImportedData) {
		logger.Error("nothing to replay: import the CSV files first with `make import-histdata`", "error", err.Error())
		os.Exit(exitNoImportedData)
	}
	if err != nil {
		logger.Error("service failed", "error", err.Error())
		os.Exit(1)
	}
}
