package domain

import (
	"fmt"
	"strconv"
	"strings"
)

const (
	// PriceDecimals is the number of decimal places of every rendered price.
	PriceDecimals = 5
	// PriceScale is the number of price points in one whole unit (10^PriceDecimals).
	PriceScale = 100000
)

// Price is a positive price held as an integer number of points (1e-5), never as a float.
type Price struct {
	points int64
}

// NewPrice creates a price from a positive number of points.
func NewPrice(points int64) (Price, error) {
	if points <= 0 {
		return Price{}, NewValidationError("price", "must be positive")
	}
	return Price{points: points}, nil
}

// Points returns the price in points.
func (p Price) Points() int64 {
	return p.points
}

// String renders the price with exactly PriceDecimals decimals.
func (p Price) String() string {
	return fmt.Sprintf("%d.%0*d", p.points/PriceScale, PriceDecimals, p.points%PriceScale)
}

// ParsePrice reads a decimal text such as "1.08000" with at most PriceDecimals significant decimals; zeros beyond
// that, as in "1.080000", carry no information and are accepted.
func ParsePrice(text string) (Price, error) {
	whole, fraction, _ := strings.Cut(text, ".")
	if len(fraction) > PriceDecimals {
		if strings.Trim(fraction[PriceDecimals:], "0") != "" {
			return Price{}, NewValidationError("price", "has more decimals than supported")
		}
		fraction = fraction[:PriceDecimals]
	}
	fraction += strings.Repeat("0", PriceDecimals-len(fraction))
	points, err := strconv.ParseInt(whole+fraction, 10, 64)
	if err != nil {
		return Price{}, NewValidationError("price", "is not a decimal number")
	}
	return NewPrice(points)
}
