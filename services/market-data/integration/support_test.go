//go:build integration

package integration

import (
	"context"
	"fmt"
	"math/rand/v2"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/jackc/pgx/v5"
	"github.com/santhosh-tekuri/jsonschema/v6"
	"github.com/twmb/franz-go/pkg/kgo"
	"github.com/twmb/franz-go/pkg/sasl/scram"
)

const (
	schemaURLPrefix    = "https://trader-assistant.local/contracts/v1/"
	defaultSchemaDir   = "/contracts/schemas"
	defaultSecrets     = "/run/secrets"
	defaultBootstrap   = "kafka:9092"
	defaultDatabase    = "postgres"
	databaseName       = "market_data"
	identifierAlphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
	instrumentLength   = 7
)

func envOrDefault(name, fallback string) string {
	if value := os.Getenv(name); value != "" {
		return value
	}
	return fallback
}

func bootstrapServers() []string {
	return strings.Split(envOrDefault("KAFKA_BOOTSTRAP", defaultBootstrap), ",")
}

func secretPath(name string) string {
	return filepath.Join(envOrDefault("SECRETS_DIR", defaultSecrets), name)
}

func readSecret(t *testing.T, name string) string {
	t.Helper()
	raw, err := os.ReadFile(secretPath(name))
	if err != nil {
		t.Fatalf("secret %s: %v (run `make secrets` and `make up`, and use make integration-market-data)", name, err)
	}
	return strings.TrimSpace(string(raw))
}

// saslOption authenticates as a Kafka account whose password lives in the named secret file.
func saslOption(t *testing.T, user, secret string) kgo.Opt {
	t.Helper()
	return kgo.SASL(scram.Auth{User: user, Pass: readSecret(t, secret)}.AsSha512Mechanism())
}

// uniqueInstrument gives each run its own Kafka keys, so messages of earlier runs never count.
func uniqueInstrument() string {
	letters := make([]byte, instrumentLength)
	for position := range letters {
		letters[position] = identifierAlphabet[rand.IntN(len(identifierAlphabet))]
	}
	return "T" + string(letters)
}

func compileSchema(t *testing.T, name string) *jsonschema.Schema {
	t.Helper()
	dir := envOrDefault("CONTRACTS_SCHEMA_DIR", defaultSchemaDir)
	compiler := jsonschema.NewCompiler()
	compiler.AssertFormat()
	for _, file := range []string{"common.schema.json", "candle.schema.json", "candle-message.schema.json", "error.schema.json", "market-source.schema.json"} {
		handle, err := os.Open(filepath.Join(dir, file))
		if err != nil {
			t.Fatal(err)
		}
		document, err := jsonschema.UnmarshalJSON(handle)
		_ = handle.Close()
		if err != nil {
			t.Fatal(err)
		}
		if err := compiler.AddResource(schemaURLPrefix+file, document); err != nil {
			t.Fatal(err)
		}
	}
	schema, err := compiler.Compile(schemaURLPrefix + name)
	if err != nil {
		t.Fatal(err)
	}
	return schema
}

// isolatedSchema creates a schema in the service's own database and drops it when the test ends.
// The role market_data owns the database, so no other account is needed.
func isolatedSchema(t *testing.T) string {
	t.Helper()
	schema := fmt.Sprintf("it_%d", rand.Int64N(1<<40))
	connection := databaseConnection(t)
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	if _, err := connection.Exec(ctx, "CREATE SCHEMA "+schema); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		cleanup := databaseConnection(t)
		defer func() { _ = cleanup.Close(context.Background()) }()
		if _, err := cleanup.Exec(context.Background(), "DROP SCHEMA "+schema+" CASCADE"); err != nil {
			t.Errorf("drop schema: %v", err)
		}
	})
	_ = connection.Close(ctx)
	return schema
}

func databaseConnection(t *testing.T) *pgx.Conn {
	t.Helper()
	config, err := pgx.ParseConfig("sslmode=disable")
	if err != nil {
		t.Fatal(err)
	}
	config.Host = envOrDefault("DATABASE_HOST", defaultDatabase)
	config.Port = 5432
	config.Database = databaseName
	config.User = databaseName
	config.Password = readSecret(t, "db_market_data_password")
	ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
	defer cancel()
	connection, err := pgx.ConnectConfig(ctx, config)
	if err != nil {
		t.Fatal(err)
	}
	return connection
}
