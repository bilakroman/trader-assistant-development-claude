package adapters

import (
	"encoding/csv"
	"errors"
	"fmt"
	"io"
	"regexp"
	"strings"
	"time"

	"trader-assistant/market-data/domain"
)

const (
	csvTimeLayout       = "2006-01-02 15:04:05"
	csvHeader           = "time_utc,open,high,low,close"
	csvHeaderWithVolume = csvHeader + ",volume"
	csvColumnsPlain     = 5
	byteOrderMark       = "\xef\xbb\xbf"
)

var csvDecimalPattern = regexp.MustCompile(`^[0-9]+(\.[0-9]+)?$`)

// HistdataFormatError names the file and the line of a row that breaks the format, the order or the OHLC relation.
type HistdataFormatError struct {
	File   string
	Line   int
	Reason string
}

// Error implements error.
func (e *HistdataFormatError) Error() string {
	return fmt.Sprintf("%s: line %d: %s", e.File, e.Line, e.Reason)
}

// HistdataCsvReader streams the rows of one `<INSTRUMENT>_M1_utc.csv` file as closed M1 candles of source histdata.
// Rows must be in strictly ascending time order; an extra `volume` column is ignored.
type HistdataCsvReader struct {
	file       string
	instrument domain.Instrument
	input      io.Closer
	rows       *csv.Reader
	m1         domain.Timeframe
	started    bool
	columns    int
	previous   time.Time
	lastLine   int
}

// NewHistdataCsvReader reads the file; fileName only labels the errors. The reader closes input on Close.
func NewHistdataCsvReader(fileName string, instrument domain.Instrument, input io.ReadCloser) (*HistdataCsvReader, error) {
	m1, err := domain.NewTimeframe("M1")
	if err != nil {
		return nil, err
	}
	rows := csv.NewReader(input)
	rows.FieldsPerRecord = -1
	rows.ReuseRecord = true
	return &HistdataCsvReader{file: fileName, instrument: instrument, input: input, rows: rows, m1: m1}, nil
}

// Next returns the next candle, or io.EOF after the last row.
func (r *HistdataCsvReader) Next() (domain.Candle, error) {
	if !r.started {
		if err := r.readHeader(); err != nil {
			return domain.Candle{}, err
		}
		r.started = true
	}
	record, err := r.rows.Read()
	if errors.Is(err, io.EOF) {
		return domain.Candle{}, io.EOF
	}
	if err != nil {
		return domain.Candle{}, r.failure(r.lastLine+1, "cannot read the row: "+err.Error())
	}
	line, _ := r.rows.FieldPos(0)
	r.lastLine = line
	return r.candleOf(record, line)
}

// Close releases the file.
func (r *HistdataCsvReader) Close() error {
	return r.input.Close()
}

func (r *HistdataCsvReader) readHeader() error {
	record, err := r.rows.Read()
	if errors.Is(err, io.EOF) {
		return r.failure(1, "the file is empty, the header "+csvHeader+" is missing")
	}
	if err != nil {
		return r.failure(1, "cannot read the header: "+err.Error())
	}
	header := strings.TrimPrefix(strings.Join(record, ","), byteOrderMark)
	if header != csvHeader && header != csvHeaderWithVolume {
		return r.failure(1, "the header must be "+csvHeader+" (volume may follow)")
	}
	r.columns = len(record)
	return nil
}

func (r *HistdataCsvReader) candleOf(record []string, line int) (domain.Candle, error) {
	if len(record) != r.columns {
		return domain.Candle{}, r.failure(line, fmt.Sprintf("expected %d fields, found %d", r.columns, len(record)))
	}
	openTime, err := time.ParseInLocation(csvTimeLayout, record[0], time.UTC)
	if err != nil {
		return domain.Candle{}, r.failure(line, "time_utc must be YYYY-MM-DD HH:MM:SS: "+record[0])
	}
	if openTime.Second() != 0 {
		return domain.Candle{}, r.failure(line, "time_utc must be at a whole minute: "+record[0])
	}
	if !r.previous.IsZero() && !openTime.After(r.previous) {
		return domain.Candle{}, r.failure(line, orderReason(openTime, r.previous))
	}
	var prices [4]domain.Price
	for position, name := range []string{"open", "high", "low", "close"} {
		if prices[position], err = r.price(name, record[position+1]); err != nil {
			return domain.Candle{}, r.failure(line, err.Error())
		}
	}
	candle, err := domain.NewCandle(domain.CandleParts{
		Instrument: r.instrument, Timeframe: r.m1, OpenTime: openTime,
		Open: prices[0], High: prices[1], Low: prices[2], Close: prices[3], Closed: true, Source: domain.SourceHistdata,
	})
	if err != nil {
		return domain.Candle{}, r.failure(line, err.Error())
	}
	r.previous = openTime
	return candle, nil
}

func (r *HistdataCsvReader) price(name, text string) (domain.Price, error) {
	if !csvDecimalPattern.MatchString(text) {
		return domain.Price{}, fmt.Errorf("%s must be a decimal number with a dot: %q", name, text)
	}
	price, err := domain.ParsePrice(text)
	if err != nil {
		return domain.Price{}, fmt.Errorf("%s: %w", name, err)
	}
	return price, nil
}

func (r *HistdataCsvReader) failure(line int, reason string) error {
	return &HistdataFormatError{File: r.file, Line: line, Reason: reason}
}

func orderReason(current, previous time.Time) string {
	if current.Equal(previous) {
		return "duplicate time " + current.Format(csvTimeLayout)
	}
	return "time " + current.Format(csvTimeLayout) + " is not after the previous row " + previous.Format(csvTimeLayout)
}
