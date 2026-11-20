package adapters

import "testing"

func TestPostgresSettingsReadThePasswordFromTheFile(t *testing.T) {
	settings, err := NewPostgresSettings("postgres", "market_data", "market_data", writePasswordFile(t, "throwaway\n"), "")

	if err != nil || settings.password != "throwaway" || settings.host != "postgres" {
		t.Errorf("%v %+v", err, settings)
	}
}

func TestPostgresSettingsWithoutPasswordFile(t *testing.T) {
	settings, err := NewPostgresSettings("localhost", "market_data", "market_data", "", "it")

	if err != nil || settings.password != "" || settings.schema != "it" {
		t.Errorf("%v %+v", err, settings)
	}
}

func TestPostgresSettingsRejectBadInput(t *testing.T) {
	cases := map[string]func() error{
		"no host":      func() error { _, err := NewPostgresSettings("", "d", "u", "", ""); return err },
		"no database":  func() error { _, err := NewPostgresSettings("h", "", "u", "", ""); return err },
		"no user":      func() error { _, err := NewPostgresSettings("h", "d", "", "", ""); return err },
		"missing file": func() error { _, err := NewPostgresSettings("h", "d", "u", "/nonexistent/password", ""); return err },
		"empty file": func() error {
			_, err := NewPostgresSettings("h", "d", "u", writePasswordFile(t, " \n"), "")
			return err
		},
	}
	for name, run := range cases {
		if run() == nil {
			t.Errorf("%s must fail", name)
		}
	}
}

func TestMigrationFilesAreEmbeddedInOrder(t *testing.T) {
	names, err := migrationNames()

	if err != nil || len(names) == 0 || names[0] != "0001_create_candles.sql" {
		t.Errorf("%v %v", names, err)
	}
	for position := 1; position < len(names); position++ {
		if names[position-1] >= names[position] {
			t.Errorf("not sorted: %v", names)
		}
	}
}
