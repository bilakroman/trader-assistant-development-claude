package domain

const (
	mixerIncrement   = 0x9e3779b97f4a7c15
	mixerMultiplyA   = 0xbf58476d1ce4e5b9
	mixerMultiplyB   = 0x94d049bb133111eb
	mixerShiftFirst  = 30
	mixerShiftSecond = 27
	mixerShiftThird  = 31
)

// Mixer derives reproducible pseudo-random numbers from a seed and any number of
// inputs. It uses the SplitMix64 finalizer, so results never change between Go
// versions or processes and no global random source is involved.
type Mixer struct {
	seed uint64
}

// NewMixer creates a mixer for a seed.
func NewMixer(seed uint64) Mixer {
	return Mixer{seed: seed}
}

// Below returns a number in [0, bound) that depends only on the seed and inputs.
func (m Mixer) Below(bound uint64, inputs ...uint64) uint64 {
	state := m.seed
	for _, input := range inputs {
		state = m.finalize(state ^ m.finalize(input))
	}
	return m.finalize(state) % bound
}

func (Mixer) finalize(value uint64) uint64 {
	value += mixerIncrement
	value = (value ^ (value >> mixerShiftFirst)) * mixerMultiplyA
	value = (value ^ (value >> mixerShiftSecond)) * mixerMultiplyB
	return value ^ (value >> mixerShiftThird)
}
