<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use DateTimeImmutable;
use StrategyManagement\Application\RunAlreadyActive;
use StrategyManagement\Application\RunRepository;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunState;

/** Test double of the run repository, including the "one active run" rule the database enforces. */
final readonly class InMemoryRunRepository implements RunRepository
{
    public function __construct(private InMemoryDatabase $database)
    {
    }

    public function add(Run $run): void
    {
        $this->database->requireAvailable();
        if ([] !== $this->activeSnapshots()) {
            throw RunAlreadyActive::create();
        }
        $snapshot = $run->snapshot();
        $this->database->runs[$snapshot->runId->toString()] = $snapshot;
        $this->database->creationOrder[] = $snapshot->runId->toString();
    }

    public function save(Run $run): void
    {
        $this->database->requireAvailable();
        $this->database->runs[$run->id()->toString()] = $run->snapshot();
    }

    public function find(RunId $id): ?Run
    {
        $this->database->requireAvailable();

        return isset($this->database->runs[$id->toString()]) ? Run::restore($this->database->runs[$id->toString()]) : null;
    }

    public function findForUpdate(RunId $id): ?Run
    {
        return $this->find($id);
    }

    public function latest(): ?Run
    {
        $this->database->requireAvailable();
        $last = end($this->database->creationOrder);

        return false === $last ? null : Run::restore($this->database->runs[$last]);
    }

    public function findActiveForUpdate(): ?Run
    {
        return $this->allActiveForUpdate()[0] ?? null;
    }

    public function allActiveForUpdate(): array
    {
        $this->database->requireAvailable();

        return array_map(Run::restore(...), $this->activeSnapshots());
    }

    public function startingCreatedAtOrBeforeForUpdate(DateTimeImmutable $instant): array
    {
        $this->database->requireAvailable();
        $starting = array_filter(
            $this->database->runs,
            static fn ($run): bool => RunState::Starting === $run->state && $run->createdAt <= $instant,
        );

        return array_map(Run::restore(...), array_values($starting));
    }

    /** @return list<\StrategyManagement\Domain\RunSnapshot> */
    private function activeSnapshots(): array
    {
        return array_values(array_filter($this->database->runs, static fn ($run): bool => $run->state->isActive()));
    }
}
