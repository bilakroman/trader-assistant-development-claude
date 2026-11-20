package domain

// MarketMode tells where the M1 candles of the stack come from.
type MarketMode struct {
	code string
}

const (
	modeGenerator = "generator"
	modeReplay    = "replay"
)

// NewMarketMode resolves the mode code (generator or replay).
func NewMarketMode(code string) (MarketMode, error) {
	switch code {
	case modeGenerator, modeReplay:
		return MarketMode{code: code}, nil
	default:
		return MarketMode{}, NewValidationError("mode", "must be one of generator, replay")
	}
}

// String returns the mode code.
func (m MarketMode) String() string {
	return m.code
}

// IsReplay tells whether candles are replayed from imported data.
func (m MarketMode) IsReplay() bool {
	return m.code == modeReplay
}

// Source returns the source of the candles of this mode.
func (m MarketMode) Source() Source {
	if m.IsReplay() {
		return SourceHistdata
	}
	return SourceSynthetic
}
