<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Persistence;

use Doctrine\DBAL\Connection;
use Doctrine\DBAL\Exception as DbalException;
use StrategyManagement\Application\RunStoreUnavailable;

/** The one database connection of the process; turns driver failures into `RunStoreUnavailable` and reconnects. */
final readonly class Database
{
    public function __construct(private Connection $connection)
    {
    }

    /**
     * @template T
     *
     * @param callable(Connection): T $work
     *
     * @return T
     *
     * @throws RunStoreUnavailable
     * @throws DbalException\UniqueConstraintViolationException
     */
    public function guard(callable $work): mixed
    {
        try {
            return $work($this->connection);
        } catch (DbalException\UniqueConstraintViolationException $error) {
            throw $error;
        } catch (DbalException $error) {
            $this->reconnectNextTime();

            throw RunStoreUnavailable::because($error->getMessage(), $error);
        }
    }

    /** Drops a connection that may be broken, so that the next statement opens a new one. */
    public function reconnectNextTime(): void
    {
        if (!$this->connection->isTransactionActive()) {
            $this->connection->close();
        }
    }
}
