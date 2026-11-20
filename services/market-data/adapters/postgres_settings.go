package adapters

import (
	"errors"
	"fmt"
	"os"
	"strings"
)

// PostgresPort is the fixed port of the database inside the compose network.
const PostgresPort = 5432

// PostgresSettings are the connection parameters of the service's own database.
type PostgresSettings struct {
	host     string
	database string
	user     string
	password string
	schema   string
}

// NewPostgresSettings reads the password from passwordFile (empty means no password, for local experiments).
// A non-empty schema becomes the search path, which lets integration tests work in an isolated schema.
func NewPostgresSettings(host, database, user, passwordFile, schema string) (PostgresSettings, error) {
	if host == "" || database == "" || user == "" {
		return PostgresSettings{}, errors.New("database settings: host, name and user are required")
	}
	settings := PostgresSettings{host: host, database: database, user: user, schema: schema}
	if passwordFile == "" {
		return settings, nil
	}
	raw, err := os.ReadFile(passwordFile)
	if err != nil {
		return PostgresSettings{}, fmt.Errorf("database settings: read password file: %w", err)
	}
	settings.password = strings.TrimSpace(string(raw))
	if settings.password == "" {
		return PostgresSettings{}, errors.New("database settings: the password file is empty")
	}
	return settings, nil
}
