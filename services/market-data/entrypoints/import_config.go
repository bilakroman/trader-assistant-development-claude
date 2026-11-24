package entrypoints

import (
	"fmt"
	"strings"

	"trader-assistant/market-data/domain"
)

const (
	// replaceFlag is the command line flag that deletes the instrument's imported rows before loading its file.
	replaceFlag = "--replace"

	defaultHistdataPath  = "/data/histdata"
	defaultMarketDataURL = "http://market-data:8080"
)

// ImportConfig is the validated configuration of the import command.
type ImportConfig struct {
	LogLevel             string
	DatabaseHost         string
	DatabaseName         string
	DatabaseUser         string
	DatabasePasswordFile string
	DatabaseSchema       string
	HistdataPath         string
	Instruments          []domain.Instrument
	MarketDataURL        string
	Replace              bool
}

// NewImportConfig reads the environment through lookup and the flags of the command line; unknown flags fail.
func NewImportConfig(lookup func(string) (string, bool), args []string) (ImportConfig, error) {
	reader := &envReader{lookup: lookup}
	config := ImportConfig{
		LogLevel:             reader.text("LOG_LEVEL", "info"),
		DatabaseHost:         reader.text("DATABASE_HOST", "postgres"),
		DatabaseName:         reader.text("DATABASE_NAME", "market_data"),
		DatabaseUser:         reader.text("DATABASE_USER", "market_data"),
		DatabasePasswordFile: reader.text("DATABASE_PASSWORD_FILE", ""),
		DatabaseSchema:       reader.text("DATABASE_SCHEMA", ""),
		HistdataPath:         reader.text("HISTDATA_PATH", defaultHistdataPath),
		MarketDataURL:        reader.text("MARKET_DATA_URL", defaultMarketDataURL),
	}
	instruments, err := parseInstruments(reader.text("HISTDATA_INSTRUMENTS", ""))
	if err != nil {
		return ImportConfig{}, err
	}
	config.Instruments = instruments
	for _, arg := range args {
		if arg == "" {
			continue
		}
		if arg != replaceFlag {
			return ImportConfig{}, fmt.Errorf("config: unknown argument %q (only %s is accepted)", arg, replaceFlag)
		}
		config.Replace = true
	}
	if reader.err != nil {
		return ImportConfig{}, reader.err
	}
	return config, nil
}

func parseInstruments(list string) ([]domain.Instrument, error) {
	var instruments []domain.Instrument
	for _, code := range strings.Split(list, ",") {
		code = strings.TrimSpace(code)
		if code == "" {
			continue
		}
		instrument, err := domain.NewInstrument(code)
		if err != nil {
			return nil, fmt.Errorf("config: HISTDATA_INSTRUMENTS: %w", err)
		}
		instruments = append(instruments, instrument)
	}
	return instruments, nil
}
