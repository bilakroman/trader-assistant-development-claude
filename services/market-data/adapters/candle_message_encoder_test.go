package adapters

import (
	"encoding/json"
	"testing"
	"time"
)

func TestEncoderBuildsKeyTypeAndPayload(t *testing.T) {
	clock := &fakeClock{now: time.Date(2026, 11, 13, 10, 0, 2, 4000000, time.UTC)}
	encoder := NewCandleMessageEncoder(clock, fixedIDs{})
	generator := newGenerator(t, 4)
	for step, wantType := range map[int]string{1: "candle.updated", 4: "candle.closed"} {
		key, value, err := encoder.Encode(versionOf(t, generator, 0, step, 7))
		if err != nil || string(key) != "EURUSD:M1" {
			t.Fatal(err, string(key))
		}
		var message map[string]any
		if err := json.Unmarshal(value, &message); err != nil {
			t.Fatal(err)
		}
		payload := message["payload"].(map[string]any)
		if message["type"] != wantType || message["producer"] != "market-data" || message["schema_version"] != float64(1) ||
			message["produced_at"] != "2026-11-13T10:00:02.004Z" || message["message_id"] != "00000000-0000-4000-8000-000000000001" ||
			payload["is_closed"] != (step == 4) || payload["sequence"] != float64(7) || payload["source"] != "synthetic" {
			t.Errorf("step %d: %s", step, value)
		}
		if _, isString := payload["open"].(string); !isString {
			t.Error("prices must be strings")
		}
	}
}

func TestRandomUUIDsAreVersion4AndUnique(t *testing.T) {
	ids := NewRandomUUIDs()
	first, second := ids.NewID(), ids.NewID()
	if first == second || len(first) != 36 || first[14] != '4' {
		t.Errorf("%s %s", first, second)
	}
}
