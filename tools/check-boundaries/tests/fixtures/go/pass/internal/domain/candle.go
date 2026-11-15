package domain

import (
	"errors"
	"fmt"

	"trader-assistant/fixture/internal/domain/price"
)

// Candle is a value object.
type Candle struct{ Close price.Price }

func Describe(c Candle) error { return errors.New(fmt.Sprint(c)) }
