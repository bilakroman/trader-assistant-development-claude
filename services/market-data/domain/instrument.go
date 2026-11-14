package domain

import "regexp"

var instrumentPattern = regexp.MustCompile(`^[A-Z0-9]{3,12}$`)

// Instrument is an instrument code such as EURUSD: uppercase, no separator.
type Instrument struct {
	code string
}

// NewInstrument validates and wraps an instrument code.
func NewInstrument(code string) (Instrument, error) {
	if !instrumentPattern.MatchString(code) {
		return Instrument{}, NewValidationError("instrument", "must match ^[A-Z0-9]{3,12}$")
	}
	return Instrument{code: code}, nil
}

// String returns the instrument code.
func (i Instrument) String() string {
	return i.code
}
