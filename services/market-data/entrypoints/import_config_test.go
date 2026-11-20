package entrypoints

import "testing"

func TestNewImportConfigDefaults(t *testing.T) {
	config, err := NewImportConfig(lookupFrom(nil), nil)

	if err != nil {
		t.Fatal(err)
	}
	if config.HistdataPath != "/data/histdata" || config.MarketDataURL != "http://market-data:8080" || config.Replace || len(config.Instruments) != 0 ||
		config.DatabaseHost != "postgres" || config.DatabaseName != "market_data" || config.DatabaseUser != "market_data" {
		t.Errorf("%+v", config)
	}
}

func TestNewImportConfigReadsInstrumentsAndTheReplaceFlag(t *testing.T) {
	config, err := NewImportConfig(lookupFrom(map[string]string{"HISTDATA_INSTRUMENTS": "EURUSD, GBPUSD,", "HISTDATA_PATH": "/x"}), []string{"--replace"})

	if err != nil || !config.Replace || len(config.Instruments) != 2 || config.Instruments[1].String() != "GBPUSD" || config.HistdataPath != "/x" {
		t.Errorf("%v %+v", err, config)
	}
}

func TestNewImportConfigIgnoresEmptyArguments(t *testing.T) {
	if config, err := NewImportConfig(lookupFrom(nil), []string{""}); err != nil || config.Replace {
		t.Errorf("an empty IMPORT_ARGS is no flag: %v %+v", err, config)
	}
}

func TestNewImportConfigFailsFast(t *testing.T) {
	if _, err := NewImportConfig(lookupFrom(map[string]string{"HISTDATA_INSTRUMENTS": "eurusd"}), nil); err == nil {
		t.Error("an invalid instrument must fail")
	}
	if _, err := NewImportConfig(lookupFrom(nil), []string{"--force"}); err == nil {
		t.Error("an unknown flag must fail")
	}
}
