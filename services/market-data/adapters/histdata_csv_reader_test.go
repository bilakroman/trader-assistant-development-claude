package adapters

import (
	"errors"
	"io"
	"strings"
	"testing"

	"trader-assistant/market-data/domain"
)

const csvFileName = "EURUSD_M1_utc.csv"

func newCsvReader(t *testing.T, content string) *HistdataCsvReader {
	t.Helper()
	instrument, _ := domain.NewInstrument("EURUSD")
	reader, err := NewHistdataCsvReader(csvFileName, instrument, io.NopCloser(strings.NewReader(content)))
	if err != nil {
		t.Fatal(err)
	}
	return reader
}

func readAll(t *testing.T, content string) ([]domain.Candle, error) {
	t.Helper()
	reader := newCsvReader(t, content)
	var candles []domain.Candle
	for {
		candle, err := reader.Next()
		if errors.Is(err, io.EOF) {
			return candles, nil
		}
		if err != nil {
			return candles, err
		}
		candles = append(candles, candle)
	}
}

func requireFormatError(t *testing.T, content string, line int, reasonPart string) {
	t.Helper()
	_, err := readAll(t, content)
	var formatErr *HistdataFormatError
	if !errors.As(err, &formatErr) {
		t.Fatalf("want a format error, got %v", err)
	}
	if formatErr.File != csvFileName || formatErr.Line != line || !strings.Contains(formatErr.Reason, reasonPart) {
		t.Errorf("got %v, want line %d containing %q", formatErr, line, reasonPart)
	}
	if !strings.Contains(formatErr.Error(), csvFileName) {
		t.Errorf("the message names the file: %s", formatErr)
	}
}

const validHeader = "time_utc,open,high,low,close\n"

func TestCsvReaderReadsRowsAsClosedHistdataM1Candles(t *testing.T) {
	candles, err := readAll(t, validHeader+"2025-03-07 20:00:00,1.08000,1.08050,1.07990,1.08020\n2025-03-07 20:01:00,1.08020,1.08020,1.08020,1.08020\n")

	if err != nil || len(candles) != 2 {
		t.Fatalf("%v %d", err, len(candles))
	}
	first := candles[0]
	if first.Timeframe().String() != "M1" || !first.IsClosed() || first.Source() != domain.SourceHistdata || first.Volume().IsPresent() ||
		first.OpenTime().Format("2006-01-02T15:04:05Z") != "2025-03-07T20:00:00Z" || first.High().Points() != 108050 {
		t.Errorf("first %+v", first)
	}
	if candles[1].High() != candles[1].Low() {
		t.Error("a row with high == low is valid")
	}
}

func TestCsvReaderIgnoresAnExtraVolumeColumn(t *testing.T) {
	candles, err := readAll(t, "time_utc,open,high,low,close,volume\n2025-03-07 20:00:00,1.08000,1.08050,1.07990,1.08020,123\n")

	if err != nil || len(candles) != 1 || candles[0].Volume().IsPresent() {
		t.Errorf("%v %d", err, len(candles))
	}
}

func TestCsvReaderAcceptsPricesWithAndWithoutAnIntegerPart(t *testing.T) {
	candles, err := readAll(t, validHeader+"2025-03-07 20:00:00,150.123,150.5,149.9,150\n")

	if err != nil || len(candles) != 1 || candles[0].Close().Points() != 15000000 {
		t.Errorf("%v %v", err, candles)
	}
}

func TestCsvReaderOfAHeaderOnlyFileYieldsNoRows(t *testing.T) {
	if candles, err := readAll(t, validHeader); err != nil || len(candles) != 0 {
		t.Errorf("%v %d", err, len(candles))
	}
}

func TestCsvReaderRule3BadHeader(t *testing.T) {
	requireFormatError(t, "time,open,high,low,close\n2025-03-07 20:00:00,1,1,1,1\n", 1, "header")
	requireFormatError(t, "time_utc,open,high,low\n", 1, "header")
	requireFormatError(t, "", 1, "empty")
}

func TestCsvReaderRule3BadTime(t *testing.T) {
	requireFormatError(t, validHeader+"2025-03-07T20:00:00Z,1.08,1.08,1.08,1.08\n", 2, "YYYY-MM-DD HH:MM:SS")
	requireFormatError(t, validHeader+"2025-03-07 20:00:00,1.08,1.08,1.08,1.08\nyesterday,1.08,1.08,1.08,1.08\n", 3, "YYYY-MM-DD HH:MM:SS")
	requireFormatError(t, validHeader+"2025-03-07 20:00:30,1.08,1.08,1.08,1.08\n", 2, "whole minute")
	requireFormatError(t, validHeader+"2025-03-07 25:00:00,1.08,1.08,1.08,1.08\n", 2, "YYYY-MM-DD HH:MM:SS")
}

func TestCsvReaderRule3HighBelowLow(t *testing.T) {
	requireFormatError(t, validHeader+"2025-03-07 20:00:00,1.08000,1.07900,1.08100,1.08000\n", 2, "high")
}

func TestCsvReaderRule3OhlcRelation(t *testing.T) {
	requireFormatError(t, validHeader+"2025-03-07 20:00:00,1.08000,1.08050,1.08010,1.08020\n", 2, "low")
	requireFormatError(t, validHeader+"2025-03-07 20:00:00,1.08000,1.08050,1.07990,1.08100\n", 2, "high")
}

func TestCsvReaderRule3DuplicateTime(t *testing.T) {
	row := "2025-03-07 20:00:00,1.08000,1.08050,1.07990,1.08020\n"
	requireFormatError(t, validHeader+row+row, 3, "duplicate")
}

func TestCsvReaderRule3DescendingTime(t *testing.T) {
	requireFormatError(t, validHeader+"2025-03-07 20:05:00,1.08,1.08,1.08,1.08\n2025-03-07 20:01:00,1.08,1.08,1.08,1.08\n", 3, "not after")
}

func TestCsvReaderRule3NonPositiveAndMalformedPrices(t *testing.T) {
	for _, price := range []string{"-1.08000", "0", "0.00000", "+1.08", "1.08e0", "abc", "", "1.000001", " 1.08"} {
		requireFormatError(t, validHeader+"2025-03-07 20:00:00,"+price+",1.08,1.08,1.08\n", 2, "open")
	}
}

func TestCsvReaderRule3WrongNumberOfFields(t *testing.T) {
	requireFormatError(t, validHeader+"2025-03-07 20:00:00,1.08,1.08,1.08\n", 2, "fields")
	requireFormatError(t, validHeader+"2025-03-07 20:00:00,1.08,1.08,1.08,1.08,7\n", 2, "fields")
}

func TestCsvReaderReportsTheLineOfTheFirstBadRowAfterGoodOnes(t *testing.T) {
	good := "2025-03-07 20:00:00,1.08000,1.08050,1.07990,1.08020\n"
	requireFormatError(t, validHeader+good+"2025-03-07 20:01:00,1.08,1.08,1.08,x\n", 3, "close")
}

func TestCsvReaderClosesTheInput(t *testing.T) {
	closer := &countingCloser{Reader: strings.NewReader(validHeader)}
	instrument, _ := domain.NewInstrument("EURUSD")
	reader, _ := NewHistdataCsvReader(csvFileName, instrument, closer)

	if err := reader.Close(); err != nil || closer.closed != 1 {
		t.Errorf("%v %d", err, closer.closed)
	}
}

type countingCloser struct {
	io.Reader
	closed int
}

func (c *countingCloser) Close() error {
	c.closed++
	return nil
}
