package adapters

import (
	"bytes"
	"encoding/json"
	"testing"
)

func TestJSONLoggerWritesContractFields(t *testing.T) {
	var out bytes.Buffer
	logger := NewJSONLogger(&out, "info", "market-data")
	logger.Debug("hidden")
	logger.Info("shown", "correlation_id", "abc")
	var line map[string]any
	if err := json.Unmarshal(out.Bytes(), &line); err != nil {
		t.Fatalf("%v: %s", err, out.String())
	}
	if line["level"] != "info" || line["service"] != "market-data" || line["message"] != "shown" || line["correlation_id"] != "abc" || line["timestamp"] == nil {
		t.Errorf("got %v", line)
	}
}

func TestJSONLoggerLevels(t *testing.T) {
	for level, wantDebug := range map[string]bool{"debug": true, "info": false, "warn": false, "error": false, "bogus": false} {
		var out bytes.Buffer
		NewJSONLogger(&out, level, "x").Debug("d")
		if (out.Len() > 0) != wantDebug {
			t.Errorf("level %s", level)
		}
	}
}
