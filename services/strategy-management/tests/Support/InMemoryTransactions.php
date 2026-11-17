<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use StrategyManagement\Application\TransactionManager;
use Throwable;

/** Test double of the transaction manager: a failed unit of work restores everything it wrote. */
final readonly class InMemoryTransactions implements TransactionManager
{
    public function __construct(private InMemoryDatabase $database)
    {
    }

    public function run(callable $work): mixed
    {
        $this->database->requireAvailable();
        $runs = $this->database->runs;
        $order = $this->database->creationOrder;
        $outbox = $this->database->outbox;
        $sequence = $this->database->nextSequence;
        try {
            return $work();
        } catch (Throwable $error) {
            $this->database->runs = $runs;
            $this->database->creationOrder = $order;
            $this->database->outbox = $outbox;
            $this->database->nextSequence = $sequence;

            throw $error;
        }
    }
}
