package application

import (
	"context"
	"errors"
	"io"
	"testing"
	"time"

	"trader-assistant/market-data/domain"
)

type fakeCandleReader struct {
	candles []domain.Candle
	failAt  int
	failure error
	closed  bool
}

func (r *fakeCandleReader) Next() (domain.Candle, error) {
	if r.failure != nil && len(r.candles) == r.failAt {
		return domain.Candle{}, r.failure
	}
	if len(r.candles) == 0 {
		return domain.Candle{}, io.EOF
	}
	candle := r.candles[0]
	r.candles = r.candles[1:]
	return candle, nil
}

func (r *fakeCandleReader) Close() error {
	r.closed = true
	return nil
}

type fakeHistdataFile struct {
	fingerprint FileFingerprint
	candles     []domain.Candle
	failure     error
}

type fakeHistdataSource struct {
	files        map[string]fakeHistdataFile
	listError    error
	asked        []domain.Instrument
	lastReader   *fakeCandleReader
	fingerprints int
}

func (s *fakeHistdataSource) Files(instruments []domain.Instrument) ([]HistdataFile, error) {
	s.asked = instruments
	if s.listError != nil {
		return nil, s.listError
	}
	var files []HistdataFile
	for name := range s.files {
		instrument, _ := domain.NewInstrument(name[:6])
		files = append(files, HistdataFile{Name: name, Instrument: instrument})
	}
	return files, nil
}

func (s *fakeHistdataSource) Fingerprint(file HistdataFile) (FileFingerprint, error) {
	s.fingerprints++
	return s.files[file.Name].fingerprint, nil
}

func (s *fakeHistdataSource) Open(file HistdataFile) (CandleReader, error) {
	entry := s.files[file.Name]
	s.lastReader = &fakeCandleReader{candles: entry.candles, failure: entry.failure}
	return s.lastReader, nil
}

type fakeImportStore struct {
	records  map[string]ImportRecord
	imported []ImportRequest
	counts   ImportCounts
	err      error
	readErr  error
}

func (s *fakeImportStore) Recorded(_ context.Context, name string) (ImportRecord, bool, error) {
	record, found := s.records[name]
	return record, found, s.readErr
}

func (s *fakeImportStore) Import(_ context.Context, request ImportRequest, candles CandleReader) (ImportCounts, error) {
	if s.err != nil {
		return ImportCounts{}, s.err
	}
	for {
		if _, err := candles.Next(); err != nil {
			if errors.Is(err, io.EOF) {
				break
			}
			return ImportCounts{}, err
		}
	}
	s.imported = append(s.imported, request)
	return s.counts, nil
}

type fakeActivity struct {
	running map[string]bool
	err     error
}

func (a fakeActivity) Running(_ context.Context, instrument domain.Instrument) (bool, error) {
	return a.running[instrument.String()], a.err
}

func importFixture(t *testing.T, files map[string]fakeHistdataFile, store *fakeImportStore, activity fakeActivity) (*HistdataImport, *fakeHistdataSource) {
	t.Helper()
	source := &fakeHistdataSource{files: files}
	return NewHistdataImport(source, store, activity, testLogger()), source
}

var sampleFingerprint = FileFingerprint{SizeBytes: 100, SHA256: "aa"}

func TestImportLoadsANewFileAndReportsTheCounts(t *testing.T) {
	store := &fakeImportStore{counts: ImportCounts{Rows: 3, Inserted: 3, FirstTime: testStart, LastTime: testStart.Add(2 * time.Minute)}}
	usecase, _ := importFixture(t, map[string]fakeHistdataFile{"EURUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0, 1, 2)}}, store, fakeActivity{})

	report, err := usecase.Run(context.Background(), ImportOptions{})

	if err != nil || len(report.Results) != 1 || report.Results[0].Status != ImportImported || report.Results[0].Counts.Inserted != 3 {
		t.Fatalf("%v %+v", err, report.Results)
	}
	if len(store.imported) != 1 || store.imported[0].Fingerprint != sampleFingerprint || store.imported[0].File.Instrument.String() != "EURUSD" {
		t.Errorf("request %+v", store.imported)
	}
}

func TestRule4AnUnchangedFileIsSkipped(t *testing.T) {
	record := ImportRecord{Fingerprint: sampleFingerprint, Rows: 3, FirstTime: testStart, LastTime: testStart.Add(2 * time.Minute)}
	store := &fakeImportStore{records: map[string]ImportRecord{"EURUSD_M1_utc.csv": record}}
	usecase, source := importFixture(t, map[string]fakeHistdataFile{"EURUSD_M1_utc.csv": {fingerprint: sampleFingerprint}}, store, fakeActivity{})

	report, err := usecase.Run(context.Background(), ImportOptions{})

	if err != nil || report.Results[0].Status != ImportUnchanged || len(store.imported) != 0 || source.lastReader != nil {
		t.Fatalf("%v %+v", err, report.Results)
	}
	if counts := report.Results[0].Counts; counts.Rows != 3 || counts.Unchanged != 3 || counts.Inserted != 0 {
		t.Errorf("counts %+v", counts)
	}
}

func TestRule4AChangedFileIsLoadedAgain(t *testing.T) {
	record := ImportRecord{Fingerprint: FileFingerprint{SizeBytes: 100, SHA256: "old"}, Rows: 3}
	store := &fakeImportStore{records: map[string]ImportRecord{"EURUSD_M1_utc.csv": record}, counts: ImportCounts{Rows: 3, Updated: 1, Unchanged: 2}}
	usecase, _ := importFixture(t, map[string]fakeHistdataFile{"EURUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0)}}, store, fakeActivity{})

	report, _ := usecase.Run(context.Background(), ImportOptions{})

	if report.Results[0].Status != ImportImported || report.Results[0].Counts.Updated != 1 {
		t.Errorf("%+v", report.Results[0])
	}
}

func TestRule4ReplaceLoadsAnUnchangedFileAgain(t *testing.T) {
	record := ImportRecord{Fingerprint: sampleFingerprint, Rows: 3}
	store := &fakeImportStore{records: map[string]ImportRecord{"EURUSD_M1_utc.csv": record}}
	usecase, _ := importFixture(t, map[string]fakeHistdataFile{"EURUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0)}}, store, fakeActivity{})

	report, _ := usecase.Run(context.Background(), ImportOptions{Replace: true})

	if report.Results[0].Status != ImportImported || len(store.imported) != 1 || !store.imported[0].Replace {
		t.Errorf("%+v %+v", report.Results[0], store.imported)
	}
}

func TestRule3AFailedFileIsReportedAndTheOtherFilesAreStillImported(t *testing.T) {
	broken := &ImportFailure{}
	files := map[string]fakeHistdataFile{
		"EURUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0, 1), failure: broken},
		"GBPUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0)},
	}
	usecase, _ := importFixture(t, files, &fakeImportStore{}, fakeActivity{})

	report, err := usecase.Run(context.Background(), ImportOptions{})

	if err != nil || len(report.Results) != 2 {
		t.Fatalf("%v %+v", err, report.Results)
	}
	if report.Results[0].Status != ImportFailed || !errors.Is(report.Results[0].Err, broken) || report.Results[1].Status != ImportImported || report.Failed() != 1 {
		t.Errorf("%+v", report.Results)
	}
}

// ImportFailure stands for a row that breaks the format.
type ImportFailure struct{}

func (*ImportFailure) Error() string { return "line 2: broken row" }

func TestRule7ImportIsRefusedWhileTheReplayOfTheInstrumentRuns(t *testing.T) {
	files := map[string]fakeHistdataFile{
		"EURUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0)},
		"GBPUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0)},
	}
	store := &fakeImportStore{}
	usecase, _ := importFixture(t, files, store, fakeActivity{running: map[string]bool{"EURUSD": true}})

	report, _ := usecase.Run(context.Background(), ImportOptions{})

	if report.Results[0].Status != ImportFailed || !errors.Is(report.Results[0].Err, ErrReplayRunning) || report.Results[1].Status != ImportImported {
		t.Errorf("%+v", report.Results)
	}
	if len(store.imported) != 1 || store.imported[0].File.Instrument.String() != "GBPUSD" {
		t.Errorf("nothing of the running instrument may be stored: %+v", store.imported)
	}
}

func TestImportReportsFailuresOfTheEnvironmentPerFile(t *testing.T) {
	files := map[string]fakeHistdataFile{"EURUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0)}}
	cases := map[string]struct {
		store    *fakeImportStore
		activity fakeActivity
	}{
		"activity check": {&fakeImportStore{}, fakeActivity{err: errBroker}},
		"record read":    {&fakeImportStore{readErr: errBroker}, fakeActivity{}},
		"store":          {&fakeImportStore{err: errBroker}, fakeActivity{}},
	}
	for name, c := range cases {
		usecase, _ := importFixture(t, files, c.store, c.activity)

		report, err := usecase.Run(context.Background(), ImportOptions{})

		if err != nil || report.Results[0].Status != ImportFailed || !errors.Is(report.Results[0].Err, errBroker) {
			t.Errorf("%s: %v %+v", name, err, report.Results)
		}
	}
}

func TestImportReportsAListingFailureAsTheErrorOfTheRun(t *testing.T) {
	usecase := NewHistdataImport(&fakeHistdataSource{listError: errBroker}, &fakeImportStore{}, fakeActivity{}, testLogger())

	if _, err := usecase.Run(context.Background(), ImportOptions{}); !errors.Is(err, errBroker) {
		t.Errorf("got %v", err)
	}
}

func TestImportPassesTheSelectedInstrumentsToTheSource(t *testing.T) {
	usecase, source := importFixture(t, nil, &fakeImportStore{}, fakeActivity{})
	instrument, _ := domain.NewInstrument("GBPUSD")

	_, _ = usecase.Run(context.Background(), ImportOptions{Instruments: []domain.Instrument{instrument}})

	if len(source.asked) != 1 || source.asked[0] != instrument {
		t.Errorf("asked %v", source.asked)
	}
}

func TestImportFilesAreProcessedInNameOrder(t *testing.T) {
	files := map[string]fakeHistdataFile{
		"GBPUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0)},
		"AUDUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0)},
		"EURUSD_M1_utc.csv": {fingerprint: sampleFingerprint, candles: histdataMinutes(t, 0)},
	}
	usecase, _ := importFixture(t, files, &fakeImportStore{}, fakeActivity{})

	report, _ := usecase.Run(context.Background(), ImportOptions{})

	for position, want := range []string{"AUDUSD_M1_utc.csv", "EURUSD_M1_utc.csv", "GBPUSD_M1_utc.csv"} {
		if report.Results[position].File.Name != want {
			t.Errorf("position %d: %s", position, report.Results[position].File.Name)
		}
	}
}

func TestImportReportTotalsSumTheFilesThatDidNotFail(t *testing.T) {
	report := ImportReport{Results: []ImportFileResult{
		{Status: ImportImported, Counts: ImportCounts{Rows: 10, Inserted: 6, Updated: 1, Unchanged: 3}},
		{Status: ImportUnchanged, Counts: ImportCounts{Rows: 5, Unchanged: 5}},
		{Status: ImportFailed, Counts: ImportCounts{Rows: 99}},
	}}

	totals := report.Totals()

	if totals.Rows != 15 || totals.Inserted != 6 || totals.Updated != 1 || totals.Unchanged != 8 || report.Failed() != 1 {
		t.Errorf("%+v", totals)
	}
}
