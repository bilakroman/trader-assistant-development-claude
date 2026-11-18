package entrypoints

import (
	"strings"
	"testing"
	"time"
)

func lookupFrom(values map[string]string) func(string) (string, bool) {
	return func(name string) (string, bool) { value, found := values[name]; return value, found }
}

func TestNewConfigDefaults(t *testing.T) {
	config, err := NewConfig(lookupFrom(nil))
	if err != nil {
		t.Fatal(err)
	}
	if config.Instrument != "EURUSD" || config.Seed != 42 || config.CandleInterval != 2*time.Second || config.UpdatesPerCandle != 4 ||
		config.HistoryCandles != 4500 || strings.Join(config.Timeframes, ",") != "M1,M5,M15" || config.DatabaseHost != "postgres" ||
		config.DatabaseName != "market_data" || config.DatabaseUser != "market_data" || config.DatabasePasswordFile != "" || config.KafkaBrokers[0] != "kafka:9092" || config.LogLevel != "info" ||
		!config.StartTime.Equal(time.Date(2026, 1, 5, 0, 0, 0, 0, time.UTC)) {
		t.Errorf("%+v", config)
	}
}

func TestNewConfigOverrides(t *testing.T) {
	config, err := NewConfig(lookupFrom(map[string]string{"GENERATOR_SEED": "7", "GENERATOR_CANDLE_INTERVAL_MS": "1000", "KAFKA_BOOTSTRAP": "a:1,b:2"}))
	if err != nil || config.Seed != 7 || config.CandleInterval != time.Second || len(config.KafkaBrokers) != 2 {
		t.Errorf("%v %+v", err, config)
	}
}

func TestNewConfigFailsFast(t *testing.T) {
	bad := []map[string]string{
		{"GENERATOR_SEED": "x"}, {"GENERATOR_START_TIME": "soon"}, {"GENERATOR_CANDLE_INTERVAL_MS": "0"},
		{"GENERATOR_UPDATES_PER_CANDLE": "0"}, {"GENERATOR_HISTORY_CANDLES": "0"},
		{"GENERATOR_START_TIME": "2026-01-05T00:05:00Z"},
	}
	for _, values := range bad {
		if _, err := NewConfig(lookupFrom(values)); err == nil {
			t.Errorf("%v must fail", values)
		}
	}
}

func TestNewConfigReadsKafkaCredentialsSettings(t *testing.T) {
	config, err := NewConfig(lookupFrom(map[string]string{"KAFKA_USERNAME": "market-data", "KAFKA_PASSWORD_FILE": "/run/secrets/kafka_market_data_password"}))
	if err != nil || config.KafkaUsername != "market-data" || config.KafkaPasswordFile != "/run/secrets/kafka_market_data_password" {
		t.Errorf("%v %+v", err, config)
	}
}

func TestNewConfigReadsDatabaseAndTimeframeSettings(t *testing.T) {
	config, err := NewConfig(lookupFrom(map[string]string{
		"DATABASE_HOST": "db", "DATABASE_NAME": "n", "DATABASE_USER": "u", "DATABASE_PASSWORD_FILE": "/run/secrets/db_market_data_password",
		"DATABASE_SCHEMA": "it", "MARKET_TIMEFRAMES": "M1,M5",
	}))
	if err != nil || config.DatabaseHost != "db" || config.DatabaseName != "n" || config.DatabaseUser != "u" ||
		config.DatabasePasswordFile != "/run/secrets/db_market_data_password" || config.DatabaseSchema != "it" || len(config.Timeframes) != 2 {
		t.Errorf("%v %+v", err, config)
	}
}
