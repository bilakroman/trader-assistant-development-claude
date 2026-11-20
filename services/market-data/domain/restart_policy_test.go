package domain

import "testing"

func TestNewRestartPolicy(t *testing.T) {
	fromStart, errFromStart := NewRestartPolicy("from-start")
	resume, errResume := NewRestartPolicy("continue")

	if errFromStart != nil || errResume != nil {
		t.Fatal(errFromStart, errResume)
	}
	if fromStart.Continues() || !resume.Continues() || fromStart.String() != "from-start" || resume.String() != "continue" {
		t.Error("policy flags are wrong")
	}
}

func TestNewRestartPolicyRejectsOtherValues(t *testing.T) {
	for _, code := range []string{"", "other", "Continue"} {
		if _, err := NewRestartPolicy(code); err == nil {
			t.Errorf("%q must be rejected", code)
		}
	}
}
