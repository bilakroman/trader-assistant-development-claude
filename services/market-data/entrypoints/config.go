// Package entrypoints holds the process wiring and the HTTP handlers of market-data.
package entrypoints

import (
	"fmt"
	"strconv"
	"strings"
	"time"
)

// ListenAddress is the fixed HTTP address of the service inside its container.
const ListenAddress = ":8080"

const quarterHourLength = 15 * time.Minute

// Config is the validated configuration, read from environment variables.
type Config struct {
	KafkaBrokers         []string
	KafkaUsername        string
	KafkaPasswordFile    string
	LogLevel             string
	Instrument           string
	Seed                 uint64
	StartTime            time.Time
	CandleInterval       time.Duration
	UpdatesPerCandle     int
	HistoryCandles       uint64
	Timeframes           []string
	DatabaseHost         string
	DatabaseName         string
	DatabaseUser         string
	DatabasePasswordFile string
	DatabaseSchema       string
}

// NewConfig reads the configuration through lookup (os.LookupEnv in production) and fails fast on invalid values.
func NewConfig(lookup func(string) (string, bool)) (Config, error) {
	reader := &envReader{lookup: lookup}
	config := Config{
		KafkaBrokers:         strings.Split(reader.text("KAFKA_BOOTSTRAP", "kafka:9092"), ","),
		KafkaUsername:        reader.text("KAFKA_USERNAME", ""),
		KafkaPasswordFile:    reader.text("KAFKA_PASSWORD_FILE", ""),
		LogLevel:             reader.text("LOG_LEVEL", "info"),
		Instrument:           reader.text("GENERATOR_INSTRUMENT", "EURUSD"),
		Seed:                 reader.unsigned("GENERATOR_SEED", 42),
		StartTime:            reader.timestamp("GENERATOR_START_TIME", "2026-01-05T00:00:00Z"),
		CandleInterval:       time.Duration(reader.unsigned("GENERATOR_CANDLE_INTERVAL_MS", 2000)) * time.Millisecond,
		UpdatesPerCandle:     int(reader.unsigned("GENERATOR_UPDATES_PER_CANDLE", 4)),
		HistoryCandles:       reader.unsigned("GENERATOR_HISTORY_CANDLES", 4500),
		Timeframes:           strings.Split(reader.text("MARKET_TIMEFRAMES", "M1,M5,M15"), ","),
		DatabaseHost:         reader.text("DATABASE_HOST", "postgres"),
		DatabaseName:         reader.text("DATABASE_NAME", "market_data"),
		DatabaseUser:         reader.text("DATABASE_USER", "market_data"),
		DatabasePasswordFile: reader.text("DATABASE_PASSWORD_FILE", ""),
		DatabaseSchema:       reader.text("DATABASE_SCHEMA", ""),
	}
	if reader.err != nil {
		return Config{}, reader.err
	}
	if config.CandleInterval <= 0 || config.UpdatesPerCandle < 1 || config.HistoryCandles < 1 {
		return Config{}, fmt.Errorf("config: interval, updates per candle and history candles must be positive")
	}
	if !alignedToQuarterHour(config.StartTime) {
		return Config{}, fmt.Errorf("config: GENERATOR_START_TIME must be aligned to 15 minutes")
	}
	return config, nil
}

func alignedToQuarterHour(instant time.Time) bool {
	return instant.UTC().Equal(instant.UTC().Truncate(quarterHourLength))
}

type envReader struct {
	lookup func(string) (string, bool)
	err    error
}

func (r *envReader) text(name, fallback string) string {
	if value, found := r.lookup(name); found && value != "" {
		return value
	}
	return fallback
}

func (r *envReader) unsigned(name string, fallback uint64) uint64 {
	raw := r.text(name, strconv.FormatUint(fallback, 10))
	value, err := strconv.ParseUint(raw, 10, 63)
	if err != nil && r.err == nil {
		r.err = fmt.Errorf("config: %s must be a non-negative integer: %w", name, err)
	}
	return value
}

func (r *envReader) timestamp(name, fallback string) time.Time {
	value, err := time.Parse(time.RFC3339, r.text(name, fallback))
	if err != nil && r.err == nil {
		r.err = fmt.Errorf("config: %s must be an RFC 3339 timestamp: %w", name, err)
	}
	return value
}
