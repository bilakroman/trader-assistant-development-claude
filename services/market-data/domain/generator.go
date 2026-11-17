package domain

import "time"

const (
	centerPoints     = 108000 // 1.08000
	anchorAmplitude  = 400
	anchorSpacing    = 60
	jitterAmplitude  = 40
	wobbleAmplitude  = 30
	spikeMaxPoints   = 60
	tagAnchor        = 1
	tagJitter        = 2
	tagWobble        = 3
	tagSpikeUpStep   = 4
	tagSpikeUp       = 5
	tagSpikeDownStep = 6
	tagSpikeDown     = 7
)

// Generator produces synthetic candle versions. It is stateless: the output
// depends only on (seed, candle index, step). The price at the boundary between
// candle N-1 and N is a pure function of N, so open(N) equals close(N-1) without
// any shared state. Prices stay within 1.08000 +/- 0.00440.
type Generator struct {
	mixer          Mixer
	instrument     Instrument
	timeframe      Timeframe
	timeline       Timeline
	stepsPerCandle int
}

// NewGenerator creates a generator that emits stepsPerCandle versions per candle.
func NewGenerator(seed uint64, instrument Instrument, timeframe Timeframe, timeline Timeline, stepsPerCandle int) (*Generator, error) {
	if stepsPerCandle < 1 {
		return nil, NewValidationError("stepsPerCandle", "must be at least 1")
	}
	return &Generator{
		mixer:          NewMixer(seed),
		instrument:     instrument,
		timeframe:      timeframe,
		timeline:       timeline,
		stepsPerCandle: stepsPerCandle,
	}, nil
}

// StepsPerCandle returns the number of versions per candle; the last one is closed.
func (g *Generator) StepsPerCandle() int {
	return g.stepsPerCandle
}

// IndexAt returns the index of the candle that opens at instant.
func (g *Generator) IndexAt(instant time.Time) (uint64, error) {
	return g.timeline.IndexOf(instant)
}

// Candle returns version `step` (1..StepsPerCandle) of candle `index`. The last step is the closed version.
func (g *Generator) Candle(index uint64, step int) (Candle, error) {
	if step < 1 || step > g.stepsPerCandle {
		return Candle{}, NewValidationError("step", "must be within 1..stepsPerCandle")
	}
	open := g.boundary(index)
	final := g.boundary(index + 1)
	high, low, closePoints := open, open, open
	for s := 1; s <= step; s++ {
		closePoints = g.closeAt(index, s, open, final)
		high = max(high, closePoints)
		low = min(low, closePoints)
	}
	if step >= g.spikeStep(tagSpikeUpStep, index) {
		high = max(high, max(open, final)+g.spike(tagSpikeUp, index))
	}
	if step >= g.spikeStep(tagSpikeDownStep, index) {
		low = min(low, min(open, final)-g.spike(tagSpikeDown, index))
	}
	return g.build(index, open, high, low, closePoints, step == g.stepsPerCandle)
}

func (g *Generator) build(index uint64, open, high, low, closePoints int64, closed bool) (Candle, error) {
	prices := make([]Price, 0, 4)
	for _, points := range []int64{open, high, low, closePoints} {
		price, err := NewPrice(points)
		if err != nil {
			return Candle{}, err
		}
		prices = append(prices, price)
	}
	return NewCandle(CandleParts{
		Instrument: g.instrument,
		Timeframe:  g.timeframe,
		OpenTime:   g.timeline.OpenTime(index),
		Open:       prices[0],
		High:       prices[1],
		Low:        prices[2],
		Close:      prices[3],
		Closed:     closed,
		Source:     SourceSynthetic,
	})
}

// boundary is the price at the start of candle `index`: a smooth bounded curve
// (interpolated random anchors) plus a small jitter.
func (g *Generator) boundary(index uint64) int64 {
	segment := index / anchorSpacing
	offset := int64(index % anchorSpacing)
	smooth := (g.anchor(segment)*(anchorSpacing-offset) + g.anchor(segment+1)*offset) / anchorSpacing
	jitter := int64(g.mixer.Below(2*jitterAmplitude+1, tagJitter, index)) - jitterAmplitude
	return centerPoints + smooth + jitter
}

func (g *Generator) anchor(segment uint64) int64 {
	return int64(g.mixer.Below(2*anchorAmplitude+1, tagAnchor, segment)) - anchorAmplitude
}

func (g *Generator) closeAt(index uint64, step int, open, final int64) int64 {
	if step == g.stepsPerCandle {
		return final
	}
	wobble := int64(g.mixer.Below(2*wobbleAmplitude+1, tagWobble, index, uint64(step))) - wobbleAmplitude
	return open + (final-open)*int64(step)/int64(g.stepsPerCandle) + wobble
}

func (g *Generator) spikeStep(tag, index uint64) int {
	return 1 + int(g.mixer.Below(uint64(g.stepsPerCandle), tag, index))
}

func (g *Generator) spike(tag, index uint64) int64 {
	return int64(g.mixer.Below(spikeMaxPoints+1, tag, index))
}
