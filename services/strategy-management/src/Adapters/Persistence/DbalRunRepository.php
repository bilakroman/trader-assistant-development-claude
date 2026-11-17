<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Persistence;

use DateTimeImmutable;
use Doctrine\DBAL\Connection;
use Doctrine\DBAL\Exception\UniqueConstraintViolationException;
use StrategyManagement\Application\RunAlreadyActive;
use StrategyManagement\Application\RunRepository;
use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\Run;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunMode;
use StrategyManagement\Domain\RunSnapshot;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StateReason;
use StrategyManagement\Domain\StateVersion;
use StrategyManagement\Domain\StrategyId;
use StrategyManagement\Domain\Timeframe;

/** Maps runs to the `runs` table. The mapping lives here, not on the domain classes. */
final readonly class DbalRunRepository implements RunRepository
{
    private const TIME_FORMAT = 'Y-m-d\TH:i:s.uP';
    private const COLUMNS = 'run_id, strategy_id, instrument, timeframe, mode, state, state_reason, state_version, created_at, started_at, stopped_at, updated_at';
    private const ACTIVE_STATES = "('starting', 'running', 'stopping')";

    public function __construct(private Database $database)
    {
    }

    public function add(Run $run): void
    {
        $snapshot = $run->snapshot();
        try {
            $this->database->guard(fn (Connection $connection): int|string => $connection->executeStatement(
                'INSERT INTO runs (run_id, strategy_id, instrument, timeframe, mode, state, state_reason, state_version, created_at, started_at, stopped_at, updated_at)
                 VALUES (:run_id, :strategy_id, :instrument, :timeframe, :mode, :state, :state_reason, :state_version, :created_at, :started_at, :stopped_at, :updated_at)',
                $this->parameters($snapshot),
            ));
        } catch (UniqueConstraintViolationException) {
            throw RunAlreadyActive::create();
        }
    }

    public function save(Run $run): void
    {
        $this->database->guard(fn (Connection $connection): int|string => $connection->executeStatement(
            'UPDATE runs SET state = :state, state_reason = :state_reason, state_version = :state_version,
                    started_at = :started_at, stopped_at = :stopped_at, updated_at = :updated_at
              WHERE run_id = :run_id',
            array_intersect_key($this->parameters($run->snapshot()), array_flip(['run_id', 'state', 'state_reason', 'state_version', 'started_at', 'stopped_at', 'updated_at'])),
        ));
    }

    public function find(RunId $id): ?Run
    {
        return $this->one('SELECT '.self::COLUMNS.' FROM runs WHERE run_id = :run_id', ['run_id' => $id->toString()]);
    }

    public function findForUpdate(RunId $id): ?Run
    {
        return $this->one('SELECT '.self::COLUMNS.' FROM runs WHERE run_id = :run_id FOR UPDATE', ['run_id' => $id->toString()]);
    }

    public function latest(): ?Run
    {
        return $this->one('SELECT '.self::COLUMNS.' FROM runs ORDER BY created_order DESC LIMIT 1', []);
    }

    public function findActiveForUpdate(): ?Run
    {
        return $this->one('SELECT '.self::COLUMNS.' FROM runs WHERE state IN '.self::ACTIVE_STATES.' FOR UPDATE', []);
    }

    public function allActiveForUpdate(): array
    {
        return $this->many('SELECT '.self::COLUMNS.' FROM runs WHERE state IN '.self::ACTIVE_STATES.' ORDER BY created_order FOR UPDATE', []);
    }

    public function startingCreatedAtOrBeforeForUpdate(DateTimeImmutable $instant): array
    {
        return $this->many(
            "SELECT ".self::COLUMNS." FROM runs WHERE state = 'starting' AND created_at <= :instant ORDER BY created_order FOR UPDATE",
            ['instant' => $instant->format(self::TIME_FORMAT)],
        );
    }

    /** @param array<string, string> $parameters */
    private function one(string $sql, array $parameters): ?Run
    {
        $runs = $this->many($sql, $parameters);

        return $runs[0] ?? null;
    }

    /**
     * @param array<string, string> $parameters
     *
     * @return list<Run>
     */
    private function many(string $sql, array $parameters): array
    {
        $rows = $this->database->guard(fn (Connection $connection): array => $connection->fetchAllAssociative($sql, $parameters));

        return array_map($this->hydrate(...), $rows);
    }

    /** @param array<string, mixed> $row */
    private function hydrate(array $row): Run
    {
        return Run::restore(new RunSnapshot(
            RunId::fromString((string) $row['run_id']),
            StrategyId::fromString((string) $row['strategy_id']),
            Instrument::fromString((string) $row['instrument']),
            Timeframe::from((string) $row['timeframe']),
            RunMode::from((string) $row['mode']),
            RunState::from((string) $row['state']),
            null === $row['state_reason'] ? null : StateReason::from((string) $row['state_reason']),
            StateVersion::fromInt((int) $row['state_version']),
            new DateTimeImmutable((string) $row['created_at']),
            null === $row['started_at'] ? null : new DateTimeImmutable((string) $row['started_at']),
            null === $row['stopped_at'] ? null : new DateTimeImmutable((string) $row['stopped_at']),
            new DateTimeImmutable((string) $row['updated_at']),
        ));
    }

    /** @return array<string, string|int|null> */
    private function parameters(RunSnapshot $run): array
    {
        return [
            'run_id' => $run->runId->toString(),
            'strategy_id' => $run->strategyId->toString(),
            'instrument' => $run->instrument->toString(),
            'timeframe' => $run->timeframe->value,
            'mode' => $run->mode->value,
            'state' => $run->state->value,
            'state_reason' => $run->stateReason?->value,
            'state_version' => $run->stateVersion->toInt(),
            'created_at' => $run->createdAt->format(self::TIME_FORMAT),
            'started_at' => $run->startedAt?->format(self::TIME_FORMAT),
            'stopped_at' => $run->stoppedAt?->format(self::TIME_FORMAT),
            'updated_at' => $run->updatedAt->format(self::TIME_FORMAT),
        ];
    }
}
