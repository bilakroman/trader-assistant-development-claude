// Command market-data serves synthetic candles over REST and publishes them to Kafka.
package main

import (
	"context"
	"net"
	"os"
	"os/signal"
	"syscall"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/entrypoints"
)

const serviceName = "market-data"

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
	if err != nil {
		logger.Error("service failed", "error", err.Error())
		os.Exit(1)
	}
}
