package domain

import "testing"

func TestNewInstrument(t *testing.T) {
	for _, code := range []string{"EURUSD", "ABC", "ABCDEFGHIJKL", "BTC2USD"} {
		instrument, err := NewInstrument(code)
		if err != nil || instrument.String() != code {
			t.Errorf("%q must be valid, got %v", code, err)
		}
	}
	for _, code := range []string{"", "AB", "eurusd", "EUR/USD", "ABCDEFGHIJKLM"} {
		if _, err := NewInstrument(code); err == nil {
			t.Errorf("%q must be rejected", code)
		}
	}
}
