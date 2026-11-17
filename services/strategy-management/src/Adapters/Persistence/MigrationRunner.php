<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Persistence;

use Doctrine\DBAL\Connection;

/**
 * Applies the versioned SQL files of the migrations directory, each once, in file name order.
 * A merged migration is never edited: a new file is added. Concurrent starters are serialised by an advisory lock.
 */
final readonly class MigrationRunner
{
    private const LOCK_KEY = 7_203_651_001;

    public function __construct(private Connection $connection, private MigrationFiles $files)
    {
    }

    /** @return list<string> the versions applied by this call */
    public function migrate(): array
    {
        $this->connection->executeStatement('SELECT pg_advisory_lock('.self::LOCK_KEY.')');
        try {
            $this->connection->executeStatement(
                'CREATE TABLE IF NOT EXISTS schema_migrations (version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())',
            );
            $applied = [];
            foreach ($this->files->versions() as $version) {
                if ($this->isApplied($version)) {
                    continue;
                }
                $this->apply($version);
                $applied[] = $version;
            }

            return $applied;
        } finally {
            $this->connection->executeStatement('SELECT pg_advisory_unlock('.self::LOCK_KEY.')');
        }
    }

    private function isApplied(string $version): bool
    {
        return false !== $this->connection->fetchOne('SELECT 1 FROM schema_migrations WHERE version = :version', ['version' => $version]);
    }

    private function apply(string $version): void
    {
        $sql = $this->files->contentOf($version);
        $this->connection->transactional(function (Connection $connection) use ($version, $sql): void {
            $connection->executeStatement($sql);
            $connection->executeStatement('INSERT INTO schema_migrations (version) VALUES (:version)', ['version' => $version]);
        });
    }
}
