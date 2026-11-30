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
		config.HistoryCandles != 18000 || strings.Join(config.Timeframes, ",") != "M1,M3,M5,M15,H1" || config.DatabaseHost != "postgres" ||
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
		{"GENERATOR_START_TIME": "2026-01-05T00:15:00Z"},
		{"MARKET_DATA_MODE": "other"}, {"REPLAY_ON_RESTART": "other"}, {"REPLAY_CANDLES_PER_SECOND": "-1"},
		{"REPLAY_CANDLES_PER_SECOND": "fast"}, {"REPLAY_START_TIME": "yesterday"},
	}
	for _, values := range bad {
		if _, err := NewConfig(lookupFrom(values)); err == nil {
			t.Errorf("%v must fail", values)
		}
	}
}

func TestNewConfigRejectsTimeframesOutsideTheEnumOrWithoutM1(t *testing.T) {
	for _, value := range []string{"M1,M2", "M5", "M3,M5,M15,H1", "M1,,M5", "m1"} {
		_, err := NewConfig(lookupFrom(map[string]string{"MARKET_TIMEFRAMES": value}))
		if err == nil {
			t.Errorf("MARKET_TIMEFRAMES=%s must fail", value)
			continue
		}
		if !strings.Contains(err.Error(), "MARKET_TIMEFRAMES") || !strings.Contains(err.Error(), "M1, M3, M5, M15, H1") {
			t.Errorf("MARKET_TIMEFRAMES=%s: message %q must name the variable and the allowed values", value, err)
		}
	}
}

func TestNewConfigAcceptsTimeframesInAnyOrderWithSpaces(t *testing.T) {
	config, err := NewConfig(lookupFrom(map[string]string{"MARKET_TIMEFRAMES": "H1, M3 ,M1"}))
	if err != nil || strings.Join(config.Timeframes, ",") != "H1,M3,M1" {
		t.Errorf("%v %+v", err, config.Timeframes)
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

func TestNewConfigDefaultsOfTheReplay(t *testing.T) {
	config, err := NewConfig(lookupFrom(nil))
	if err != nil {
		t.Fatal(err)
	}
	if config.Mode.IsReplay() || config.RestartPolicy.Continues() || config.ReplayRate != 5 || !config.ReplayStartTime.IsZero() {
		t.Errorf("%+v", config)
	}
}

func TestNewConfigReadsTheReplaySettings(t *testing.T) {
	config, err := NewConfig(lookupFrom(map[string]string{
		"MARKET_DATA_MODE": "replay", "REPLAY_ON_RESTART": "continue", "REPLAY_CANDLES_PER_SECOND": "0",
		"REPLAY_START_TIME": "2025-01-15T00:00:00Z", "MARKET_INSTRUMENT": "GBPUSD",
	}))
	if err != nil {
		t.Fatal(err)
	}
	if !config.Mode.IsReplay() || !config.RestartPolicy.Continues() || config.ReplayRate != 0 ||
		!config.ReplayStartTime.Equal(time.Date(2025, 1, 15, 0, 0, 0, 0, time.UTC)) || config.Instrument != "GBPUSD" {
		t.Errorf("%+v", config)
	}
}

func TestNewConfigNamesTheVariableThatIsWrong(t *testing.T) {
	cases := map[string]string{"MARKET_DATA_MODE": "other", "REPLAY_ON_RESTART": "other", "REPLAY_CANDLES_PER_SECOND": "-1"}
	for name, value := range cases {
		_, err := NewConfig(lookupFrom(map[string]string{name: value}))
		if err == nil || !strings.Contains(err.Error(), name) {
			t.Errorf("%s=%s: got %v", name, value, err)
		}
	}
}

func TestNewConfigStartTimeOfTheGeneratorIsAlignedToOneHour(t *testing.T) {
	if _, err := NewConfig(lookupFrom(map[string]string{"GENERATOR_START_TIME": "2026-01-05T10:00:00Z"})); err != nil {
		t.Errorf("a full hour is accepted: %v", err)
	}
	_, err := NewConfig(lookupFrom(map[string]string{"GENERATOR_START_TIME": "2026-01-05T10:15:00Z"}))
	if err == nil || !strings.Contains(err.Error(), "GENERATOR_START_TIME") {
		t.Errorf("a quarter of an hour is rejected: %v", err)
	}
}
