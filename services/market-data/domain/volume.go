package domain

import (
	"fmt"
	"strconv"
	"strings"
)

const (
	// VolumeDecimals is the number of decimal places a volume keeps.
	VolumeDecimals = 8
	volumeScale    = 100_000_000
)

// Volume is the optional traded volume of a candle: absent, or a non-negative decimal held as an integer count
// of 1e-8 units, never as a float. An aggregate carries a volume only if all its M1 candles do (streams.md rule 6).
type Volume struct {
	units   int64
	present bool
}

// NoVolume is the volume of a candle whose source has none.
func NoVolume() Volume {
	return Volume{}
}

// ParseVolume reads a decimal text such as "137" or "12.5".
func ParseVolume(text string) (Volume, error) {
	whole, fraction, _ := strings.Cut(text, ".")
	if len(fraction) > VolumeDecimals {
		return Volume{}, NewValidationError("volume", "has more decimals than supported")
	}
	fraction += strings.Repeat("0", VolumeDecimals-len(fraction))
	units, err := strconv.ParseInt(whole+fraction, 10, 64)
	if whole == "" || err != nil || strings.HasPrefix(whole, "-") || strings.HasPrefix(whole, "+") {
		return Volume{}, NewValidationError("volume", "is not a non-negative decimal number")
	}
	return Volume{units: units, present: true}, nil
}

// IsPresent tells whether the candle has a volume.
func (v Volume) IsPresent() bool {
	return v.present
}

// Plus adds two volumes; the sum is absent unless both are present.
func (v Volume) Plus(other Volume) Volume {
	if !v.present || !other.present {
		return NoVolume()
	}
	return Volume{units: v.units + other.units, present: true}
}

// String renders the volume without trailing zeros, "" when absent.
func (v Volume) String() string {
	if !v.present {
		return ""
	}
	whole, fraction := v.units/volumeScale, v.units%volumeScale
	if fraction == 0 {
		return strconv.FormatInt(whole, 10)
	}
	digits := strings.TrimRight(fmt.Sprintf("%0*d", VolumeDecimals, fraction), "0")
	return strconv.FormatInt(whole, 10) + "." + digits
}
