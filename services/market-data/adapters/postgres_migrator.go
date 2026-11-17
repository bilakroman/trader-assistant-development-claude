package adapters

import (
	"context"
	"embed"
	"fmt"
	"sort"
	"strings"

	"github.com/jackc/pgx/v5/pgxpool"
)

//go:embed migrations/*.sql
var migrationFiles embed.FS

const (
	migrationsDirectory = "migrations"
	// migrationLockKey serialises concurrent starts; any constant works because the lock is per database.
	migrationLockKey = 7301120

	createVersionTable = `CREATE TABLE IF NOT EXISTS schema_migrations (
    version    text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now())`
)

// PostgresMigrator applies the embedded, versioned SQL files in name order, each once.
// A file that has been applied is never read again, so merged migrations are never edited.
type PostgresMigrator struct {
	store *PostgresCandleStore
}

// NewPostgresMigrator creates a migrator for the database of the store.
func NewPostgresMigrator(store *PostgresCandleStore) *PostgresMigrator {
	return &PostgresMigrator{store: store}
}

// Apply runs every migration that is not recorded yet.
func (m *PostgresMigrator) Apply(ctx context.Context) error {
	connection, err := m.store.pool.Acquire(ctx)
	if err != nil {
		return fmt.Errorf("migrate: acquire connection: %w", err)
	}
	defer connection.Release()
	if _, err := connection.Exec(ctx, "SELECT pg_advisory_lock($1)", migrationLockKey); err != nil {
		return fmt.Errorf("migrate: lock: %w", err)
	}
	defer func() {
		// The lock is released with the session anyway; this only shortens the wait of another instance.
		_, _ = connection.Exec(context.WithoutCancel(ctx), "SELECT pg_advisory_unlock($1)", migrationLockKey)
	}()
	if _, err := connection.Exec(ctx, createVersionTable); err != nil {
		return fmt.Errorf("migrate: create version table: %w", err)
	}
	names, err := migrationNames()
	if err != nil {
		return err
	}
	for _, name := range names {
		if err := m.applyOne(ctx, connection, name); err != nil {
			return err
		}
	}
	return nil
}

func (m *PostgresMigrator) applyOne(ctx context.Context, connection *pgxpool.Conn, name string) (err error) {
	var applied bool
	if err := connection.QueryRow(ctx, "SELECT EXISTS (SELECT 1 FROM schema_migrations WHERE version = $1)", name).Scan(&applied); err != nil {
		return fmt.Errorf("migrate %s: check: %w", name, err)
	}
	if applied {
		return nil
	}
	script, err := migrationFiles.ReadFile(migrationsDirectory + "/" + name)
	if err != nil {
		return fmt.Errorf("migrate %s: read: %w", name, err)
	}
	transaction, err := connection.Begin(ctx)
	if err != nil {
		return fmt.Errorf("migrate %s: begin: %w", name, err)
	}
	defer func() {
		if err != nil {
			// The original error is the one to report; a failed rollback only means the connection is gone.
			_ = transaction.Rollback(context.WithoutCancel(ctx))
		}
	}()
	if _, err = transaction.Exec(ctx, string(script)); err != nil {
		return fmt.Errorf("migrate %s: run: %w", name, err)
	}
	if _, err = transaction.Exec(ctx, "INSERT INTO schema_migrations (version) VALUES ($1)", name); err != nil {
		return fmt.Errorf("migrate %s: record: %w", name, err)
	}
	if err = transaction.Commit(ctx); err != nil {
		return fmt.Errorf("migrate %s: commit: %w", name, err)
	}
	return nil
}

func migrationNames() ([]string, error) {
	entries, err := migrationFiles.ReadDir(migrationsDirectory)
	if err != nil {
		return nil, fmt.Errorf("migrate: list files: %w", err)
	}
	names := make([]string, 0, len(entries))
	for _, entry := range entries {
		if strings.HasSuffix(entry.Name(), ".sql") {
			names = append(names, entry.Name())
		}
	}
	sort.Strings(names)
	return names, nil
}
