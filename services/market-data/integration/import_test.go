//go:build integration

package integration

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"trader-assistant/market-data/adapters"
	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
	"trader-assistant/market-data/entrypoints"
)

type importFixture struct {
	schema  string
	store   *adapters.PostgresCandleStore
	usecase *application.HistdataImport
}

type noReplay struct{}

func (noReplay) Running(context.Context, domain.Instrument) (bool, error) { return false, nil }

func newImportFixture(t *testing.T, directory string) *importFixture {
	t.Helper()
	schema := isolatedSchema(t)
	store := openStoreOf(t, schema, domain.SourceHistdata)
	if err := adapters.NewPostgresMigrator(store).Apply(context.Background()); err != nil {
		t.Fatal(err)
	}
	return &importFixture{schema: schema, store: store, usecase: newImportUsecase(t, store, directory, noReplay{})}
}

func newImportUsecase(t *testing.T, store *adapters.PostgresCandleStore, directory string, activity application.ReplayActivity) *application.HistdataImport {
	t.Helper()
	histdata, err := adapters.NewHistdataDirectory(directory)
	if err != nil {
		t.Fatal(err)
	}
	return application.NewHistdataImport(histdata, adapters.NewPostgresImportStore(store), activity, adapters.NewJSONLogger(os.Stderr, "info", "import-test"))
}

func (f *importFixture) run(t *testing.T, usecase *application.HistdataImport, options application.ImportOptions) application.ImportReport {
	t.Helper()
	report, err := usecase.Run(context.Background(), options)
	if err != nil {
		t.Fatal(err)
	}
	return report
}

// tableChecksum is the row count and a checksum over the whole table, the two numbers AC-I3-02 compares.
func tableChecksum(t *testing.T, schema string) (int64, string) {
	t.Helper()
	connection := databaseConnection(t)
	defer func() { _ = connection.Close(context.Background()) }()
	var count int64
	var checksum string
	err := connection.QueryRow(context.Background(), `SELECT count(*), COALESCE(md5(string_agg(instrument || open_time::text || open::text || high::text || low::text || close::text, ',' ORDER BY instrument, open_time)), '')
		FROM `+schema+`.imported_candles`).Scan(&count, &checksum)
	if err != nil {
		t.Fatal(err)
	}
	return count, checksum
}

func rowCount(t *testing.T, schema, table, where string, args ...any) int64 {
	t.Helper()
	connection := databaseConnection(t)
	defer func() { _ = connection.Close(context.Background()) }()
	var count int64
	if err := connection.QueryRow(context.Background(), "SELECT count(*) FROM "+schema+"."+table+" WHERE "+where, args...).Scan(&count); err != nil {
		t.Fatal(err)
	}
	return count
}

func copyDirectory(t *testing.T, from string) string {
	t.Helper()
	to := t.TempDir()
	entries, err := os.ReadDir(from)
	if err != nil {
		t.Fatal(err)
	}
	for _, entry := range entries {
		content, err := os.ReadFile(filepath.Join(from, entry.Name()))
		if err != nil {
			t.Fatal(err)
		}
		writeTextFile(t, to, entry.Name(), string(content))
	}
	return to
}

func TestImportIsIdempotentAndUpdatesOnlyWhatChanged(t *testing.T) {
	rows := fixtureRows()
	directory := t.TempDir()
	writeFixtureFile(t, directory, "EURUSD", rows)
	writeFixtureFile(t, directory, "GBPUSD", rows[:30])
	fixture := newImportFixture(t, directory)

	first := fixture.run(t, fixture.usecase, application.ImportOptions{})

	if len(first.Results) != 2 || first.Failed() != 0 {
		t.Fatalf("%+v", first.Results)
	}
	for position, want := range []int64{int64(len(rows)), 30} {
		counts := first.Results[position].Counts
		if first.Results[position].Status != application.ImportImported || counts.Rows != want || counts.Inserted != want || counts.Updated != 0 || counts.Unchanged != 0 {
			t.Errorf("first run, file %d: %+v", position, first.Results[position])
		}
	}
	if !first.Results[0].Counts.FirstTime.Equal(rows[0].openTime) || !first.Results[0].Counts.LastTime.Equal(lastRow(rows).openTime) {
		t.Errorf("bounds %+v", first.Results[0].Counts)
	}
	count, checksum := tableChecksum(t, fixture.schema)
	assertImportRecord(t, fixture.schema, directory, "EURUSD_M1_utc.csv", int64(len(rows)), rows[0].openTime, lastRow(rows).openTime)
	importedAt := importedAtOf(t, fixture.schema, "EURUSD_M1_utc.csv")

	second := fixture.run(t, fixture.usecase, application.ImportOptions{})

	for _, result := range second.Results {
		if result.Status != application.ImportUnchanged || result.Counts.Inserted != 0 || result.Counts.Updated != 0 {
			t.Errorf("second run: %+v", result)
		}
	}
	if againCount, againChecksum := tableChecksum(t, fixture.schema); againCount != count || againChecksum != checksum {
		t.Errorf("the second run changed the table: %d %s -> %d %s", count, checksum, againCount, againChecksum)
	}
	if !importedAtOf(t, fixture.schema, "EURUSD_M1_utc.csv").Equal(importedAt) {
		t.Error("an unchanged file is not even recorded again")
	}

	changed := copyDirectory(t, directory)
	modified := rows[10]
	modified.high += 7
	writeFixtureFile(t, changed, "EURUSD", append(append(append([]fixtureRow{}, rows[:10]...), modified), rows[11:]...))
	third := fixture.run(t, newImportUsecase(t, fixture.store, changed, noReplay{}), application.ImportOptions{})

	if third.Results[0].Status != application.ImportImported || third.Results[0].Counts.Updated != 1 || third.Results[0].Counts.Inserted != 0 ||
		third.Results[0].Counts.Unchanged != int64(len(rows))-1 || third.Results[1].Status != application.ImportUnchanged {
		t.Errorf("third run: %+v", third.Results)
	}
	if got := rowCount(t, fixture.schema, "imported_candles", "instrument = 'EURUSD' AND high = $1::numeric", priceText(modified.high)); got != 1 {
		t.Errorf("the changed row holds the new price: %d", got)
	}
}

func assertImportRecord(t *testing.T, schema, directory, fileName string, rows int64, first, last time.Time) {
	t.Helper()
	content, err := os.ReadFile(filepath.Join(directory, fileName))
	if err != nil {
		t.Fatal(err)
	}
	sum := sha256.Sum256(content)
	connection := databaseConnection(t)
	defer func() { _ = connection.Close(context.Background()) }()
	var (
		size          int64
		checksum      string
		count         int64
		firstT, lastT time.Time
	)
	err = connection.QueryRow(context.Background(),
		"SELECT size_bytes, sha256, rows, first_time, last_time FROM "+schema+".import_files WHERE file_name = $1", fileName).Scan(&size, &checksum, &count, &firstT, &lastT)
	if err != nil {
		t.Fatal(err)
	}
	if size != int64(len(content)) || checksum != hex.EncodeToString(sum[:]) || count != rows || !firstT.Equal(first) || !lastT.Equal(last) {
		t.Errorf("import_files: %d %s %d %s %s", size, checksum, count, firstT, lastT)
	}
}

func importedAtOf(t *testing.T, schema, fileName string) time.Time {
	t.Helper()
	connection := databaseConnection(t)
	defer func() { _ = connection.Close(context.Background()) }()
	var importedAt time.Time
	if err := connection.QueryRow(context.Background(), "SELECT imported_at FROM "+schema+".import_files WHERE file_name = $1", fileName).Scan(&importedAt); err != nil {
		t.Fatal(err)
	}
	return importedAt
}

func TestImportReplaceMakesTheRowsOfTheInstrumentEqualTheFile(t *testing.T) {
	rows := fixtureRows()
	directory := t.TempDir()
	writeFixtureFile(t, directory, "EURUSD", rows[:50])
	fixture := newImportFixture(t, directory)
	fixture.run(t, fixture.usecase, application.ImportOptions{})
	connection := databaseConnection(t)
	_, err := connection.Exec(context.Background(), "INSERT INTO "+fixture.schema+".imported_candles VALUES ('EURUSD', '2020-01-01T00:00:00Z', 1, 1, 1, 1)")
	_ = connection.Close(context.Background())
	if err != nil {
		t.Fatal(err)
	}

	report := fixture.run(t, fixture.usecase, application.ImportOptions{Replace: true})

	if report.Results[0].Status != application.ImportImported || report.Results[0].Counts.Inserted != 50 {
		t.Errorf("%+v", report.Results[0])
	}
	if got := rowCount(t, fixture.schema, "imported_candles", "instrument = 'EURUSD'"); got != 50 {
		t.Errorf("rows %d, the file has 50", got)
	}
	if got := rowCount(t, fixture.schema, "imported_candles", "open_time = '2020-01-01T00:00:00Z'"); got != 0 {
		t.Error("the row that is not in the file must be gone")
	}
}

func TestImportRowsMissingFromAChangedFileAreKept(t *testing.T) {
	rows := fixtureRows()
	directory := t.TempDir()
	writeFixtureFile(t, directory, "EURUSD", rows[:50])
	fixture := newImportFixture(t, directory)
	fixture.run(t, fixture.usecase, application.ImportOptions{})
	shorter := copyDirectory(t, directory)
	writeFixtureFile(t, shorter, "EURUSD", rows[:40])

	fixture.run(t, newImportUsecase(t, fixture.store, shorter, noReplay{}), application.ImportOptions{})

	if got := rowCount(t, fixture.schema, "imported_candles", "instrument = 'EURUSD'"); got != 50 {
		t.Errorf("rows missing from a changed file are not deleted: %d", got)
	}
}

func TestImportFailuresRollBackTheFileAndTheOtherFilesStillLoad(t *testing.T) {
	good := fixtureRows()[:20]
	directory := t.TempDir()
	writeFixtureFile(t, directory, "GOODPAIR", good)
	invalid := map[string]string{
		"BADHEADER": "time,open,high,low,close\n2025-03-07 20:00:00,1.08,1.08,1.08,1.08\n",
		"BADTIME":   csvHeaderLine + "\n2025-03-07 20:00:00,1.08,1.08,1.08,1.08\n2025-03-07T20:01:00Z,1.08,1.08,1.08,1.08\n",
		"HIGHBELOW": csvHeaderLine + "\n2025-03-07 20:00:00,1.08000,1.07900,1.08100,1.08000\n",
		"DUPLICATE": csvHeaderLine + "\n2025-03-07 20:00:00,1.08,1.08,1.08,1.08\n2025-03-07 20:00:00,1.08,1.08,1.08,1.08\n",
		"DESCENDS":  csvHeaderLine + "\n2025-03-07 20:05:00,1.08,1.08,1.08,1.08\n2025-03-07 20:01:00,1.08,1.08,1.08,1.08\n",
		"NEGATIVE":  csvHeaderLine + "\n2025-03-07 20:00:00,1.08,1.08,1.08,1.08\n2025-03-07 20:01:00,-1.08,1.08,1.08,1.08\n",
	}
	for instrument, content := range invalid {
		writeTextFile(t, directory, instrument+"_M1_utc.csv", content)
	}
	fixture := newImportFixture(t, directory)

	report := fixture.run(t, fixture.usecase, application.ImportOptions{})

	if report.Failed() != len(invalid) {
		t.Fatalf("every invalid file fails: %+v", report.Results)
	}
	for _, result := range report.Results {
		if result.File.Instrument.String() == "GOODPAIR" {
			if result.Status != application.ImportImported {
				t.Errorf("the valid file of the same run is imported: %+v", result)
			}
			continue
		}
		var format *adapters.HistdataFormatError
		if !errors.As(result.Err, &format) || format.File != result.File.Name || format.Line < 1 || !strings.Contains(result.Err.Error(), result.File.Name) {
			t.Errorf("%s: the error names the file and the line: %v", result.File.Name, result.Err)
		}
		if rowCount(t, fixture.schema, "imported_candles", "instrument = $1", result.File.Instrument.String()) != 0 ||
			rowCount(t, fixture.schema, "import_files", "file_name = $1", result.File.Name) != 0 {
			t.Errorf("%s: nothing of a failed file is stored", result.File.Name)
		}
	}
	if got := rowCount(t, fixture.schema, "imported_candles", "instrument = 'GOODPAIR'"); got != int64(len(good)) {
		t.Errorf("the valid file has %d rows stored", got)
	}
}

func TestImportServiceExitsWithAnErrorWhenAFileFailsAndWhenTheDirectoryIsMissing(t *testing.T) {
	directory := t.TempDir()
	writeTextFile(t, directory, "BADHEADER_M1_utc.csv", "nonsense\n")
	if err := importCandles(t, isolatedSchema(t), directory); !errors.Is(err, entrypoints.ErrFilesFailed) {
		t.Errorf("a failed file: %v", err)
	}
	missing := filepath.Join(t.TempDir(), "absent")
	env := map[string]string{"HISTDATA_PATH": missing, "DATABASE_PASSWORD_FILE": secretPath("db_market_data_password")}
	config, err := entrypoints.NewImportConfig(lookupIn(env), nil)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := entrypoints.NewImportService(config, adapters.NewJSONLogger(os.Stderr, "info", "import-test")); err == nil || !strings.Contains(err.Error(), missing) {
		t.Errorf("a missing directory is reported with its path: %v", err)
	}
}

type runningReplay struct{}

func (runningReplay) Running(context.Context, domain.Instrument) (bool, error) { return true, nil }

func TestImportIsRefusedWhileTheReplayOfTheInstrumentRuns(t *testing.T) {
	directory := t.TempDir()
	writeFixtureFile(t, directory, "EURUSD", fixtureRows()[:20])
	fixture := newImportFixture(t, directory)

	report := fixture.run(t, newImportUsecase(t, fixture.store, directory, runningReplay{}), application.ImportOptions{})

	if report.Results[0].Status != application.ImportFailed || !errors.Is(report.Results[0].Err, application.ErrReplayRunning) {
		t.Errorf("%+v", report.Results[0])
	}
	if rowCount(t, fixture.schema, "imported_candles", "true") != 0 {
		t.Error("nothing is imported while the replay runs")
	}
}
