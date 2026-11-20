<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Persistence;

use Doctrine\DBAL\Connection;
use StrategyManagement\Application\RunStoreUnavailable;
use StrategyManagement\Application\TransactionManager;

/**
 * One PostgreSQL transaction per unit of work. Every writer first takes the same transaction-level advisory lock, so
 * outbox sequence numbers are assigned in commit order.
 */
final readonly class DbalTransactionManager implements TransactionManager
{
    private const WRITER_LOCK_KEY = 7_203_651_002;

    public function __construct(private Database $database)
    {
    }

    public function run(callable $work): mixed
    {
        try {
            return $this->database->guard(fn (Connection $connection): mixed => $connection->transactional(function (Connection $connection) use ($work): mixed {
                $connection->executeStatement('SELECT pg_advisory_xact_lock('.self::WRITER_LOCK_KEY.')');

                return $work();
            }));
        } catch (RunStoreUnavailable $error) {
            $this->database->reconnectNextTime();

            throw $error;
        }
    }
}
