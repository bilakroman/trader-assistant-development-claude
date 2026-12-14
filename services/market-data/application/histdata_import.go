package application

import (
	"context"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"sort"
	"time"

	"trader-assistant/market-data/domain"
)

// ErrReplayRunning means the replay of the instrument is running or paused, so its imported data must not change (rule 7).
var ErrReplayRunning = errors.New("the replay of this instrument is running or paused; stop the stack first")

// FileFingerprint identifies the content of a file: its size and the SHA-256 of its bytes.
type FileFingerprint struct {
	SizeBytes int64
	SHA256    string
}

// HistdataFile is a CSV file of the import directory, named <INSTRUMENT>_M1_utc.csv.
type HistdataFile struct {
	Name       string
	Instrument domain.Instrument
}

// CandleReader streams the M1 candles of one file in file order.
type CandleReader interface {
	// Next returns the next candle, io.EOF after the last one, or an error naming the file and the line of the
	// first row that breaks the format, the order or the OHLC relation.
	Next() (domain.Candle, error)
	// Close releases the file.
	Close() error
}

// HistdataSource is the directory with the CSV files.
type HistdataSource interface {
	// Files lists the files of the instruments, ordered by name. Without instruments every file is listed; an
	// instrument without a file is an error.
	Files(instruments []domain.Instrument) ([]HistdataFile, error)
	// Fingerprint reads the file once, in a stream, and returns its size and SHA-256.
	Fingerprint(file HistdataFile) (FileFingerprint, error)
	// Open starts reading the candles of the file.
	Open(file HistdataFile) (CandleReader, error)
}

// ImportRecord is what import_files holds about a file that was imported before.
type ImportRecord struct {
	Fingerprint FileFingerprint
	Rows        int64
	FirstTime   time.Time
	LastTime    time.Time
}

// ImportCounts is the outcome of loading one file.
type ImportCounts struct {
	Rows      int64
	Inserted  int64
	Updated   int64
	Unchanged int64
	FirstTime time.Time
	LastTime  time.Time
}

// ImportRequest asks the store to load one file in one transaction.
type ImportRequest struct {
	File        HistdataFile
	Fingerprint FileFingerprint
	// Replace deletes the instrument's imported rows first, in the same transaction.
	Replace bool
}

// ImportStore writes the imported candles and the record of each file.
type ImportStore interface {
	// Recorded returns the record of a file, found is false when it was never imported.
	Recorded(ctx context.Context, fileName string) (record ImportRecord, found bool, err error)
	// Import loads every candle of the reader and records the file, all or nothing: any error rolls everything back.
	Import(ctx context.Context, request ImportRequest, candles CandleReader) (ImportCounts, error)
}

// ReplayActivity tells whether a replay of an instrument is running or paused.
type ReplayActivity interface {
	// Running is true when market-data answers that the replay of the instrument is running or paused; an unreachable
	// market-data is not running.
	Running(ctx context.Context, instrument domain.Instrument) (bool, error)
}

// ImportStatus tells what happened to one file.
type ImportStatus string

// The outcomes of a file.
const (
	ImportImported  ImportStatus = "imported"
	ImportUnchanged ImportStatus = "unchanged"
	ImportFailed    ImportStatus = "failed"
)

// ImportFileResult is the outcome for one file.
type ImportFileResult struct {
	File   HistdataFile
	Status ImportStatus
	Counts ImportCounts
	Err    error
}

// ImportReport is the outcome of one run: every file in order.
type ImportReport struct {
	Results []ImportFileResult
}

// Failed counts the files that failed.
func (r ImportReport) Failed() int {
	failed := 0
	for _, result := range r.Results {
		if result.Status == ImportFailed {
			failed++
		}
	}
	return failed
}

// Totals sums the counts of the files that were not failed.
func (r ImportReport) Totals() ImportCounts {
	var totals ImportCounts
	for _, result := range r.Results {
		if result.Status == ImportFailed {
			continue
		}
		totals.Rows += result.Counts.Rows
		totals.Inserted += result.Counts.Inserted
		totals.Updated += result.Counts.Updated
		totals.Unchanged += result.Counts.Unchanged
	}
	return totals
}

// ImportOptions are the choices of one run.
type ImportOptions struct {
	// Instruments limits the run to these instruments; empty means every file of the directory.
	Instruments []domain.Instrument
	// Replace deletes the imported rows of each instrument before loading its file.
	Replace bool
}

// HistdataImport imports the CSV files idempotently (docs/design-i3.md, "Import command"): an unchanged file is
// skipped, a changed or new one is merged in one transaction, a broken one is rolled back and the run goes on.
type HistdataImport struct {
	source   HistdataSource
	store    ImportStore
	activity ReplayActivity
	logger   *slog.Logger
}

// NewHistdataImport wires the use case.
func NewHistdataImport(source HistdataSource, store ImportStore, activity ReplayActivity, logger *slog.Logger) *HistdataImport {
	return &HistdataImport{source: source, store: store, activity: activity, logger: logger}
}

// Run imports every selected file and reports each one; the error is for failures of the run itself, a file that
// failed is in the report.
func (i *HistdataImport) Run(ctx context.Context, options ImportOptions) (ImportReport, error) {
	files, err := i.source.Files(options.Instruments)
	if err != nil {
		return ImportReport{}, fmt.Errorf("list files: %w", err)
	}
	sort.Slice(files, func(a, b int) bool { return files[a].Name < files[b].Name })
	var report ImportReport
	for _, file := range files {
		result := i.importFile(ctx, file, options.Replace)
		i.log(result)
		report.Results = append(report.Results, result)
		if ctx.Err() != nil {
			return report, ctx.Err()
		}
	}
	return report, nil
}

func (i *HistdataImport) importFile(ctx context.Context, file HistdataFile, replace bool) ImportFileResult {
	running, err := i.activity.Running(ctx, file.Instrument)
	if err != nil {
		return failedResult(file, fmt.Errorf("check the replay: %w", err))
	}
	if running {
		return failedResult(file, ErrReplayRunning)
	}
	fingerprint, err := i.source.Fingerprint(file)
	if err != nil {
		return failedResult(file, fmt.Errorf("read: %w", err))
	}
	record, found, err := i.store.Recorded(ctx, file.Name)
	if err != nil {
		return failedResult(file, fmt.Errorf("read the import record: %w", err))
	}
	if found && record.Fingerprint == fingerprint && !replace {
		counts := ImportCounts{Rows: record.Rows, Unchanged: record.Rows, FirstTime: record.FirstTime, LastTime: record.LastTime}
		return ImportFileResult{File: file, Status: ImportUnchanged, Counts: counts}
	}
	counts, err := i.load(ctx, file, fingerprint, replace)
	if err != nil {
		return failedResult(file, err)
	}
	return ImportFileResult{File: file, Status: ImportImported, Counts: counts}
}

func (i *HistdataImport) load(ctx context.Context, file HistdataFile, fingerprint FileFingerprint, replace bool) (ImportCounts, error) {
	candles, err := i.source.Open(file)
	if err != nil {
		return ImportCounts{}, fmt.Errorf("open: %w", err)
	}
	counts, err := i.store.Import(ctx, ImportRequest{File: file, Fingerprint: fingerprint, Replace: replace}, candles)
	closeErr := candles.Close()
	if err != nil {
		return ImportCounts{}, err
	}
	if closeErr != nil && !errors.Is(closeErr, io.EOF) {
		return ImportCounts{}, fmt.Errorf("close: %w", closeErr)
	}
	return counts, nil
}

func (i *HistdataImport) log(result ImportFileResult) {
	if result.Status == ImportFailed {
		i.logger.Error("file failed", "file", result.File.Name, "instrument", result.File.Instrument.String(), "error", result.Err.Error())
		return
	}
	i.logger.Info("file "+string(result.Status), "file", result.File.Name, "instrument", result.File.Instrument.String(),
		"status", string(result.Status), "rows", result.Counts.Rows, "inserted", result.Counts.Inserted, "updated", result.Counts.Updated,
		"unchanged", result.Counts.Unchanged, "first_time", result.Counts.FirstTime.Format(time.RFC3339), "last_time", result.Counts.LastTime.Format(time.RFC3339))
}

func failedResult(file HistdataFile, err error) ImportFileResult {
	return ImportFileResult{File: file, Status: ImportFailed, Err: err}
}
