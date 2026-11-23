package domain

// RestartPolicy tells where a replay begins when market-data starts again (decision D-059).
type RestartPolicy struct {
	code string
}

const (
	policyFromStart = "from-start"
	policyContinue  = "continue"
)

// NewRestartPolicy resolves the policy code (from-start or continue).
func NewRestartPolicy(code string) (RestartPolicy, error) {
	switch code {
	case policyFromStart, policyContinue:
		return RestartPolicy{code: code}, nil
	default:
		return RestartPolicy{}, NewValidationError("restart policy", "must be one of from-start, continue")
	}
}

// String returns the policy code.
func (p RestartPolicy) String() string {
	return p.code
}

// Continues tells whether a replay resumes after the last published candle instead of starting over.
func (p RestartPolicy) Continues() bool {
	return p.code == policyContinue
}
