package application

import "context"

// Check states.
const (
	StateOK          = "ok"
	StateUnavailable = "unavailable"
)

// ReadinessReport is the outcome of a readiness check.
type ReadinessReport struct {
	checks map[string]string
}

// Ready tells whether every check passed.
func (r ReadinessReport) Ready() bool {
	for _, state := range r.checks {
		if state != StateOK {
			return false
		}
	}
	return true
}

// Status returns "ok" or "unavailable".
func (r ReadinessReport) Status() string {
	if r.Ready() {
		return StateOK
	}
	return StateUnavailable
}

// Checks returns a copy of the individual check states.
func (r ReadinessReport) Checks() map[string]string {
	copied := make(map[string]string, len(r.checks))
	for name, state := range r.checks {
		copied[name] = state
	}
	return copied
}

// Readiness is ready when the database answers, the history exists and the producer is connected.
type Readiness struct {
	history   HistoryState
	store     StoreHealth
	publisher PublisherHealth
}

// NewReadiness creates the readiness use case.
func NewReadiness(history HistoryState, store StoreHealth, publisher PublisherHealth) *Readiness {
	return &Readiness{history: history, store: store, publisher: publisher}
}

// Check evaluates all conditions.
func (r *Readiness) Check(ctx context.Context) ReadinessReport {
	checks := map[string]string{"database": StateUnavailable, "history": StateUnavailable, "kafka": StateUnavailable}
	if r.store.Ping(ctx) == nil {
		checks["database"] = StateOK
	}
	if r.history.HistoryLoaded() {
		checks["history"] = StateOK
	}
	if r.publisher.Ping(ctx) == nil {
		checks["kafka"] = StateOK
	}
	return ReadinessReport{checks: checks}
}
