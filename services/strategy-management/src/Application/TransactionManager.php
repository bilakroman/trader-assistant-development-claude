<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** Runs a unit of work in one database transaction: all of it commits, or none of it. */
interface TransactionManager
{
    /**
     * @template T
     *
     * @param callable(): T $work
     *
     * @return T
     *
     * @throws RunStoreUnavailable
     */
    public function run(callable $work): mixed;
}
