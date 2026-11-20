package adapters

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"sort"

	"trader-assistant/market-data/application"
	"trader-assistant/market-data/domain"
)

var histdataFilePattern = regexp.MustCompile(`^([A-Z0-9]{3,12})_M1_utc\.csv$`)

// HistdataDirectory is the directory with the CSV files, mounted read-only into the import container.
type HistdataDirectory struct {
	path string
}

// NewHistdataDirectory checks that path is a directory.
func NewHistdataDirectory(path string) (*HistdataDirectory, error) {
	info, err := os.Stat(path)
	if err != nil {
		return nil, fmt.Errorf("histdata directory %s: %w", path, err)
	}
	if !info.IsDir() {
		return nil, fmt.Errorf("histdata directory %s: not a directory", path)
	}
	return &HistdataDirectory{path: path}, nil
}

// Files lists the files named <INSTRUMENT>_M1_utc.csv, by name; only the given instruments when there are any.
// An instrument without a file is an error.
func (d *HistdataDirectory) Files(instruments []domain.Instrument) ([]application.HistdataFile, error) {
	entries, err := os.ReadDir(d.path)
	if err != nil {
		return nil, fmt.Errorf("read histdata directory: %w", err)
	}
	wanted := make(map[string]bool, len(instruments))
	for _, instrument := range instruments {
		wanted[instrument.String()] = true
	}
	found := make(map[string]bool, len(instruments))
	var files []application.HistdataFile
	for _, entry := range entries {
		match := histdataFilePattern.FindStringSubmatch(entry.Name())
		if match == nil || !d.isRegular(entry.Name()) {
			continue
		}
		instrument, err := domain.NewInstrument(match[1])
		if err != nil {
			continue
		}
		if len(wanted) > 0 && !wanted[match[1]] {
			continue
		}
		found[match[1]] = true
		files = append(files, application.HistdataFile{Name: entry.Name(), Instrument: instrument})
	}
	for _, instrument := range instruments {
		if !found[instrument.String()] {
			return nil, fmt.Errorf("no file %s_M1_utc.csv for the instrument %s", instrument, instrument)
		}
	}
	sort.Slice(files, func(a, b int) bool { return files[a].Name < files[b].Name })
	return files, nil
}

// Fingerprint streams the file through SHA-256.
func (d *HistdataDirectory) Fingerprint(file application.HistdataFile) (application.FileFingerprint, error) {
	input, err := os.Open(filepath.Join(d.path, file.Name))
	if err != nil {
		return application.FileFingerprint{}, err
	}
	defer func() { _ = input.Close() }()
	hash := sha256.New()
	size, err := io.Copy(hash, input)
	if err != nil {
		return application.FileFingerprint{}, err
	}
	return application.FileFingerprint{SizeBytes: size, SHA256: hex.EncodeToString(hash.Sum(nil))}, nil
}

// Open starts reading the candles of the file.
func (d *HistdataDirectory) Open(file application.HistdataFile) (application.CandleReader, error) {
	input, err := os.Open(filepath.Join(d.path, file.Name))
	if err != nil {
		return nil, err
	}
	reader, err := NewHistdataCsvReader(file.Name, file.Instrument, input)
	if err != nil {
		_ = input.Close()
		return nil, err
	}
	return reader, nil
}

func (d *HistdataDirectory) isRegular(name string) bool {
	info, err := os.Stat(filepath.Join(d.path, name))
	return err == nil && info.Mode().IsRegular()
}
