package adapters

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"io"
	"os"
	"path/filepath"
	"testing"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

func writeFile(t *testing.T, directory, name, content string) {
	t.Helper()
	if err := os.WriteFile(filepath.Join(directory, name), []byte(content), 0o600); err != nil {
		t.Fatal(err)
	}
}

func newDirectory(t *testing.T, files map[string]string) *HistdataDirectory {
	t.Helper()
	directory := t.TempDir()
	for name, content := range files {
		writeFile(t, directory, name, content)
	}
	histdata, err := NewHistdataDirectory(directory)
	if err != nil {
		t.Fatal(err)
	}
	return histdata
}

func instrumentsOf(t *testing.T, codes ...string) []domain.Instrument {
	t.Helper()
	instruments := make([]domain.Instrument, 0, len(codes))
	for _, code := range codes {
		instrument, err := domain.NewInstrument(code)
		if err != nil {
			t.Fatal(err)
		}
		instruments = append(instruments, instrument)
	}
	return instruments
}

func TestHistdataDirectoryMustExist(t *testing.T) {
	if _, err := NewHistdataDirectory(filepath.Join(t.TempDir(), "missing")); err == nil {
		t.Error("a missing directory must be rejected")
	}
	file := filepath.Join(t.TempDir(), "file")
	if err := os.WriteFile(file, nil, 0o600); err != nil {
		t.Fatal(err)
	}
	if _, err := NewHistdataDirectory(file); err == nil {
		t.Error("a file is not a directory")
	}
}

func TestRule1HistdataDirectoryListsOnlyFilesNamedByTheInstrumentPattern(t *testing.T) {
	directory := newDirectory(t, map[string]string{
		"GBPUSD_M1_utc.csv": "x", "EURUSD_M1_utc.csv": "x", "EURUSD_M5_utc.csv": "x", "eurusd_M1_utc.csv": "x", "notes.txt": "x",
	})
	if err := os.Mkdir(filepath.Join(directory.path, "USDJPY_M1_utc.csv"), 0o700); err != nil {
		t.Fatal(err)
	}

	files, err := directory.Files(nil)

	if err != nil || len(files) != 2 || files[0].Name != "EURUSD_M1_utc.csv" || files[1].Instrument.String() != "GBPUSD" {
		t.Errorf("%v %+v", err, files)
	}
}

func TestRule1HistdataDirectoryFiltersByTheListedInstruments(t *testing.T) {
	directory := newDirectory(t, map[string]string{"GBPUSD_M1_utc.csv": "x", "EURUSD_M1_utc.csv": "x"})

	files, err := directory.Files(instrumentsOf(t, "GBPUSD"))

	if err != nil || len(files) != 1 || files[0].Name != "GBPUSD_M1_utc.csv" {
		t.Errorf("%v %+v", err, files)
	}
}

func TestRule1AListedInstrumentWithoutAFileIsAnError(t *testing.T) {
	directory := newDirectory(t, map[string]string{"EURUSD_M1_utc.csv": "x"})

	if _, err := directory.Files(instrumentsOf(t, "EURUSD", "USDJPY")); err == nil {
		t.Error("USDJPY has no file")
	}
}

func TestRule4FingerprintIsTheSizeAndTheSha256OfTheContent(t *testing.T) {
	content := "time_utc,open,high,low,close\n"
	directory := newDirectory(t, map[string]string{"EURUSD_M1_utc.csv": content})
	files, _ := directory.Files(nil)

	fingerprint, err := directory.Fingerprint(files[0])

	sum := sha256.Sum256([]byte(content))
	if err != nil || fingerprint.SizeBytes != int64(len(content)) || fingerprint.SHA256 != hex.EncodeToString(sum[:]) {
		t.Errorf("%v %+v", err, fingerprint)
	}
}

func TestHistdataDirectoryOpensTheFileAsACandleReader(t *testing.T) {
	directory := newDirectory(t, map[string]string{"EURUSD_M1_utc.csv": validHeader + "2025-03-07 20:00:00,1.08000,1.08050,1.07990,1.08020\n"})
	files, _ := directory.Files(nil)

	reader, err := directory.Open(files[0])
	if err != nil {
		t.Fatal(err)
	}
	candle, errNext := reader.Next()
	_, errEnd := reader.Next()

	if errNext != nil || candle.Open().Points() != 108000 || !errors.Is(errEnd, io.EOF) || reader.Close() != nil {
		t.Errorf("%v %v", errNext, errEnd)
	}
}

func TestHistdataDirectoryReportsAMissingFile(t *testing.T) {
	directory := newDirectory(t, nil)
	instrument := instrumentsOf(t, "EURUSD")[0]
	file := application.HistdataFile{Name: "EURUSD_M1_utc.csv", Instrument: instrument}

	if _, err := directory.Fingerprint(file); err == nil {
		t.Error("fingerprint of a missing file")
	}
	if _, err := directory.Open(file); err == nil {
		t.Error("open of a missing file")
	}
}
