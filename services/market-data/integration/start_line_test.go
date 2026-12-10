//go:build integration

package integration

import (
	"bytes"
	"encoding/json"
	"strings"
	"sync"
	"testing"
)

const startLineMessage = "service started"

// lockedBuffer collects the log lines that the service writes from several goroutines.
type lockedBuffer struct {
	mutex  sync.Mutex
	buffer bytes.Buffer
}

func (b *lockedBuffer) Write(data []byte) (int, error) {
	b.mutex.Lock()
	defer b.mutex.Unlock()
	return b.buffer.Write(data)
}

func (b *lockedBuffer) lines() []string {
	b.mutex.Lock()
	defer b.mutex.Unlock()
	return strings.Split(strings.TrimSpace(b.buffer.String()), "\n")
}

// TestServiceWritesOneStartLineWhenItCanServe is the check of TD-10: one JSON line "service started" at level info,
// written before the service answers its first request.
func TestServiceWritesOneStartLineWhenItCanServe(t *testing.T) {
	instrument := uniqueInstrument()
	schema := isolatedSchema(t)
	var log lockedBuffer

	service := startServiceLogging(t, instrument, schema, nil, &log)
	service.waitReady(t, firstStartDeadline)
	service.stop(t)

	var starts []map[string]any
	for _, line := range log.lines() {
		var entry map[string]any
		if err := json.Unmarshal([]byte(line), &entry); err != nil {
			t.Fatalf("log line is not JSON: %v: %s", err, line)
		}
		if entry["message"] == startLineMessage {
			starts = append(starts, entry)
		}
	}
	if len(starts) != 1 {
		t.Fatalf("want exactly one %q line, got %d", startLineMessage, len(starts))
	}
	if starts[0]["level"] != "info" || starts[0]["service"] != "market-data" || starts[0]["timestamp"] == nil {
		t.Errorf("start line has wrong fields: %v", starts[0])
	}
}
