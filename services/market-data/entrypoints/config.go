// Package entrypoints holds the process wiring and the HTTP handlers of market-data.
package entrypoints

import (
	"fmt"
	"strconv"
	"strings"
	"time"

	"trader-assistant/market-data/domain"
)

// ListenAddress is the fixed HTTP address of the service inside its container.
const ListenAddress = ":8080"

const hourLength = time.Hour

// requiredTimeframe is the timeframe every other one is aggregated from, so it must always be served.
const requiredTimeframe = "M1"

// Config is the validated configuration, read from environment variables.
type Config struct {
	Mode                 domain.MarketMode
	RestartPolicy        domain.RestartPolicy
	ReplayStartTime      time.Time
	ReplayRate           uint64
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
		Instrument:           reader.text("MARKET_INSTRUMENT", "EURUSD"),
		ReplayRate:           reader.unsigned("REPLAY_CANDLES_PER_SECOND", 5),
		Seed:                 reader.unsigned("GENERATOR_SEED", 42),
		StartTime:            reader.timestamp("GENERATOR_START_TIME", "2026-01-05T00:00:00Z"),
		CandleInterval:       time.Duration(reader.unsigned("GENERATOR_CANDLE_INTERVAL_MS", 2000)) * time.Millisecond,
		UpdatesPerCandle:     int(reader.unsigned("GENERATOR_UPDATES_PER_CANDLE", 4)),
		HistoryCandles:       reader.unsigned("GENERATOR_HISTORY_CANDLES", 18000),
		Timeframes:           reader.timeframes("MARKET_TIMEFRAMES", "M1,M3,M5,M15,H1"),
		DatabaseHost:         reader.text("DATABASE_HOST", "postgres"),
		DatabaseName:         reader.text("DATABASE_NAME", "market_data"),
		DatabaseUser:         reader.text("DATABASE_USER", "market_data"),
		DatabasePasswordFile: reader.text("DATABASE_PASSWORD_FILE", ""),
		DatabaseSchema:       reader.text("DATABASE_SCHEMA", ""),
	}
	config.Mode = reader.mode("MARKET_DATA_MODE", "generator")
	config.RestartPolicy = reader.restartPolicy("REPLAY_ON_RESTART", "from-start")
	config.ReplayStartTime = reader.optionalTimestamp("REPLAY_START_TIME")
	if reader.err != nil {
		return Config{}, reader.err
	}
	if config.CandleInterval <= 0 || config.UpdatesPerCandle < 1 || config.HistoryCandles < 1 {
		return Config{}, fmt.Errorf("config: interval, updates per candle and history candles must be positive")
	}
	if !alignedToHour(config.StartTime) {
		return Config{}, fmt.Errorf("config: GENERATOR_START_TIME must be aligned to 1 hour")
	}
	return config, nil
}

func alignedToHour(instant time.Time) bool {
	return instant.UTC().Equal(instant.UTC().Truncate(hourLength))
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

func (r *envReader) optionalTimestamp(name string) time.Time {
	raw := r.text(name, "")
	if raw == "" {
		return time.Time{}
	}
	value, err := time.Parse(time.RFC3339, raw)
	if err != nil && r.err == nil {
		r.err = fmt.Errorf("config: %s must be an RFC 3339 timestamp: %w", name, err)
	}
	return value.UTC()
}

// timeframes reads a comma-separated list of timeframe codes of the contract enum that includes M1 (NC-I4-01).
func (r *envReader) timeframes(name, fallback string) []string {
	raw := r.text(name, fallback)
	codes := strings.Split(raw, ",")
	includesBase := false
	for position, code := range codes {
		codes[position] = strings.TrimSpace(code)
		if _, err := domain.NewTimeframe(codes[position]); err != nil {
			r.rejectTimeframes(name, raw)
			return nil
		}
		includesBase = includesBase || codes[position] == requiredTimeframe
	}
	if !includesBase {
		r.rejectTimeframes(name, raw)
		return nil
	}
	return codes
}

func (r *envReader) rejectTimeframes(name, raw string) {
	if r.err == nil {
		r.err = fmt.Errorf("config: %s must list only the timeframes %s and include %s, got %q",
			name, strings.Join(domain.TimeframeCodes(), ", "), requiredTimeframe, raw)
	}
}

func (r *envReader) mode(name, fallback string) domain.MarketMode {
	mode, err := domain.NewMarketMode(r.text(name, fallback))
	if err != nil && r.err == nil {
		r.err = fmt.Errorf("config: %s must be one of generator, replay", name)
	}
	return mode
}

func (r *envReader) restartPolicy(name, fallback string) domain.RestartPolicy {
	policy, err := domain.NewRestartPolicy(r.text(name, fallback))
	if err != nil && r.err == nil {
		r.err = fmt.Errorf("config: %s must be one of from-start, continue", name)
	}
	return policy
}
