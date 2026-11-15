// Package domain holds the entities, value objects and domain services of market-data.
// It depends on nothing but the standard library.
package domain

import "fmt"

// ValidationError reports a value that breaks a domain invariant.
type ValidationError struct {
	Field  string
	Reason string
}

// NewValidationError builds a ValidationError for one field.
func NewValidationError(field, reason string) *ValidationError {
	return &ValidationError{Field: field, Reason: reason}
}

// Error implements error.
func (e *ValidationError) Error() string {
	return fmt.Sprintf("invalid %s: %s", e.Field, e.Reason)
}
