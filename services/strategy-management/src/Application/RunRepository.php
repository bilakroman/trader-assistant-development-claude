<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use DateTimeImmutable;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;

/**
 * Stores runs. The `...ForUpdate` methods lock the rows they return until the surrounding transaction ends.
 *
 * @throws RunStoreUnavailable every method, when the database does not answer
 */
interface RunRepository
{
    /** @throws RunAlreadyActive when the database refuses a second active run */
    public function add(Run $run): void;

    public function save(Run $run): void;

    public function find(RunId $id): ?Run;

    public function findForUpdate(RunId $id): ?Run;

    /** The run with the highest creation time, active or not. */
    public function latest(): ?Run;

    public function findActiveForUpdate(): ?Run;

    /** @return list<Run> every starting, running or stopping run */
    public function allActiveForUpdate(): array;

    /** @return list<Run> starting runs created at or before the instant */
    public function startingCreatedAtOrBeforeForUpdate(DateTimeImmutable $instant): array;
}
