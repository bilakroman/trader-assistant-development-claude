//go:build integration

package integration

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

const (
	csvHeaderLine = "time_utc,open,high,low,close"
	csvTimeFormat = "2006-01-02 15:04:05"
	pointsPerUnit = 100000
)

// fixtureRow is one M1 row of the generated CSV file, prices in points of 1e-5.
type fixtureRow struct {
	openTime time.Time
	open     int64
	high     int64
	low      int64
	closing  int64
}

// fixtureSegment is a stretch of consecutive minutes; the gaps between segments are the weekend and the missing hour.
type fixtureSegment struct {
	from    time.Time
	minutes int
	missing []time.Time
}

var fixtureFriday = time.Date(2025, 3, 7, 20, 0, 0, 0, time.UTC)
var fixtureSunday = time.Date(2025, 3, 9, 22, 0, 0, 0, time.UTC)

// fixtureSegments covers: a normal stretch, single missing minutes (the first and the last of an M5 interval and one in the middle),
// a whole missing M5 interval, the Friday close with the weekend gap, a missing hour, and an hour whose last M5 interval is missing.
func fixtureSegments() []fixtureSegment {
	return []fixtureSegment{
		{
			from: fixtureFriday, minutes: 120, // Friday 20:00 .. 21:59, then the weekend gap
			missing: []time.Time{
				fixtureFriday.Add(5 * time.Minute),  // first minute of M5 20:05
				fixtureFriday.Add(14 * time.Minute), // last minute of M5 20:10
				fixtureFriday.Add(32 * time.Minute), // a minute inside M5 20:30
				fixtureFriday.Add(40 * time.Minute), // the whole M5 20:40 ..
				fixtureFriday.Add(41 * time.Minute),
				fixtureFriday.Add(42 * time.Minute),
				fixtureFriday.Add(43 * time.Minute),
				fixtureFriday.Add(44 * time.Minute),
			},
		},
		{
			from: fixtureSunday, minutes: 60, // Sunday 22:00 .. 22:59
		},
		{
			from: fixtureSunday.Add(2 * time.Hour), minutes: 97, // 00:00 .. 01:36 after a missing hour 23:00; the data ends inside M5, M15 and H1
			missing: []time.Time{
				fixtureSunday.Add(2*time.Hour + 55*time.Minute), // 00:55 .. 00:59: the last M5 interval of the hour is missing
				fixtureSunday.Add(2*time.Hour + 56*time.Minute),
				fixtureSunday.Add(2*time.Hour + 57*time.Minute),
				fixtureSunday.Add(2*time.Hour + 58*time.Minute),
				fixtureSunday.Add(2*time.Hour + 59*time.Minute),
			},
		},
	}
}

// fixtureRows builds the rows deterministically from the minute index.
func fixtureRows() []fixtureRow {
	var rows []fixtureRow
	for _, segment := range fixtureSegments() {
		skipped := map[time.Time]bool{}
		for _, minute := range segment.missing {
			skipped[minute] = true
		}
		for offset := 0; offset < segment.minutes; offset++ {
			openTime := segment.from.Add(time.Duration(offset) * time.Minute)
			if skipped[openTime] {
				continue
			}
			rows = append(rows, rowAt(len(rows), openTime))
		}
	}
	return rows
}

func rowAt(index int, openTime time.Time) fixtureRow {
	open := int64(108000 + (index*7)%500)
	closing := open + int64((index*13)%40-20)
	high := max(open, closing) + int64(index%5)*3
	low := min(open, closing) - int64((index*3)%4)*2
	if index%50 == 49 { // a flat candle: high == low
		return fixtureRow{openTime: openTime, open: open, high: open, low: open, closing: open}
	}
	return fixtureRow{openTime: openTime, open: open, high: high, low: low, closing: closing}
}

func priceText(value int64) string {
	return fmt.Sprintf("%d.%05d", value/pointsPerUnit, value%pointsPerUnit)
}

func (r fixtureRow) csvLine() string {
	return strings.Join([]string{r.openTime.Format(csvTimeFormat), priceText(r.open), priceText(r.high), priceText(r.low), priceText(r.closing)}, ",")
}

func writeFixtureFile(t *testing.T, directory, instrument string, rows []fixtureRow) {
	t.Helper()
	lines := []string{csvHeaderLine}
	for _, row := range rows {
		lines = append(lines, row.csvLine())
	}
	writeTextFile(t, directory, instrument+"_M1_utc.csv", strings.Join(lines, "\n")+"\n")
}

func writeTextFile(t *testing.T, directory, name, content string) {
	t.Helper()
	if err := os.WriteFile(filepath.Join(directory, name), []byte(content), 0o600); err != nil {
		t.Fatal(err)
	}
}

// expectedCandle is an aggregate computed by the oracle.
type expectedCandle struct {
	openTime                 time.Time
	open, high, low, closing string
}

// oracleAggregates computes the closed aggregates of the whole file with code that shares nothing with the service:
// every interval with at least one row yields one candle from the first row's open, the extremes and the last row's close.
func oracleAggregates(rows []fixtureRow, minutes int) []expectedCandle {
	width := time.Duration(minutes) * time.Minute
	var result []expectedCandle
	for _, row := range rows {
		start := row.openTime.Truncate(width)
		if len(result) == 0 || !result[len(result)-1].openTime.Equal(start) {
			result = append(result, expectedCandle{
				openTime: start, open: priceText(row.open), high: priceText(row.high), low: priceText(row.low), closing: priceText(row.closing),
			})
		}
		current := &result[len(result)-1]
		current.high = priceText(max(parsePoints(current.high), row.high))
		current.low = priceText(min(parsePoints(current.low), row.low))
		current.closing = priceText(row.closing)
	}
	return result
}

func parsePoints(text string) int64 {
	var whole, fraction int64
	if _, err := fmt.Sscanf(text, "%d.%d", &whole, &fraction); err != nil {
		panic(err)
	}
	return whole*pointsPerUnit + fraction
}

// rowsInInterval returns the rows of one interval of the given width.
func rowsInInterval(rows []fixtureRow, start time.Time, minutes int) []fixtureRow {
	end := start.Add(time.Duration(minutes) * time.Minute)
	var inside []fixtureRow
	for _, row := range rows {
		if !row.openTime.Before(start) && row.openTime.Before(end) {
			inside = append(inside, row)
		}
	}
	return inside
}
