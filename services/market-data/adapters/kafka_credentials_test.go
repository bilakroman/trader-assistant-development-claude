package adapters

import (
	"os"
	"path/filepath"
	"testing"
)

func writePasswordFile(t *testing.T, content string) string {
	t.Helper()
	path := filepath.Join(t.TempDir(), "password")
	if err := os.WriteFile(path, []byte(content), 0o600); err != nil {
		t.Fatal(err)
	}
	return path
}

func TestNewKafkaCredentialsWithoutSettingsMeansNoAuthentication(t *testing.T) {
	credentials, err := NewKafkaCredentials("", "")
	if err != nil || len(credentials.clientOptions()) != 0 {
		t.Errorf("%v %+v", err, credentials)
	}
}

func TestNewKafkaCredentialsReadsPasswordWithoutTrailingNewline(t *testing.T) {
	credentials, err := NewKafkaCredentials("market-data", writePasswordFile(t, "secret-value\n"))
	if err != nil || credentials.password != "secret-value" || len(credentials.clientOptions()) != 1 {
		t.Errorf("%v", err)
	}
}

func TestNewKafkaCredentialsFailsFast(t *testing.T) {
	cases := []struct{ name, user, file string }{
		{"user without file", "market-data", ""},
		{"file without user", "", "/run/secrets/x"},
		{"missing file", "market-data", filepath.Join(t.TempDir(), "absent")},
		{"empty file", "market-data", writePasswordFile(t, "\n")},
	}
	for _, c := range cases {
		if _, err := NewKafkaCredentials(c.user, c.file); err == nil {
			t.Errorf("%s must fail", c.name)
		}
	}
}
