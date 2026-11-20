<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Persistence;

use Doctrine\DBAL\Connection;
use Doctrine\DBAL\Exception as DbalException;
use StrategyManagement\Application\ReadinessCheck;

/** Ready when the database answers and every migration of the service is applied. */
final readonly class DatabaseReadiness implements ReadinessCheck
{
    public function __construct(private Connection $connection, private MigrationFiles $files)
    {
    }

    public function name(): string
    {
        return 'database';
    }

    public function isReady(): bool
    {
        try {
            $applied = $this->connection->fetchFirstColumn('SELECT version FROM schema_migrations');
        } catch (DbalException) {
            $this->connection->close();

            return false;
        }

        return [] === array_diff($this->files->versions(), $applied);
    }
}
