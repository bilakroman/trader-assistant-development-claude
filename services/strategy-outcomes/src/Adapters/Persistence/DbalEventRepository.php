<?php

declare(strict_types=1);

namespace StrategyOutcomes\Adapters\Persistence;

use DateTimeImmutable;
use DateTimeZone;
use Doctrine\DBAL\Connection;
use Doctrine\DBAL\Exception as DbalException;
use Doctrine\DBAL\Exception\DriverException;
use StrategyOutcomes\Application\EventNotStorable;
use StrategyOutcomes\Application\EventRepository;
use StrategyOutcomes\Application\EventStoreUnavailable;
use StrategyOutcomes\Application\StoreOutcome;
use StrategyOutcomes\Domain\EventDetails;
use StrategyOutcomes\Domain\EventId;
use StrategyOutcomes\Domain\EventText;
use StrategyOutcomes\Domain\EventTime;
use StrategyOutcomes\Domain\EventType;
use StrategyOutcomes\Domain\RunId;
use StrategyOutcomes\Domain\Sequence;
use StrategyOutcomes\Domain\StrategyEvent;
use StrategyOutcomes\Domain\StrategyId;
use Throwable;

/**
 * PostgreSQL storage of strategy events: one table, primary key `event_id`, unique `(run_id, sequence)`.
 * `ON CONFLICT DO NOTHING` without a target covers both keys, so a redelivery of an event never fails the insert.
 */
final readonly class DbalEventRepository implements EventRepository
{
    private const TIMESTAMP_FORMAT = 'Y-m-d H:i:s.uP';
    private const SQLSTATE_DATA_EXCEPTION_CLASS = '22';

    private const INSERT = <<<'SQL'
        INSERT INTO strategy_events (event_id, run_id, strategy_id, sequence, event_time, type, content_text, details, stored_at)
        VALUES (:event_id, :run_id, :strategy_id, :sequence, :event_time, :type, :content_text, CAST(:details AS jsonb), :stored_at)
        ON CONFLICT DO NOTHING
        SQL;

    private const SELECT_AFTER = <<<'SQL'
        SELECT event_id, run_id, strategy_id, sequence, event_time AT TIME ZONE 'UTC' AS event_time, type, content_text, details::text AS details
        FROM strategy_events
        WHERE run_id = :run_id AND sequence > :after_sequence
        ORDER BY sequence ASC
        LIMIT :limit
        SQL;

    public function __construct(private Connection $connection)
    {
    }

    public function store(StrategyEvent $event, DateTimeImmutable $storedAt): StoreOutcome
    {
        try {
            $affected = $this->connection->executeStatement(self::INSERT, [
                'event_id' => $event->eventId()->toString(),
                'run_id' => $event->runId()->toString(),
                'strategy_id' => $event->strategyId()->toString(),
                'sequence' => $event->sequence()->toInt(),
                'event_time' => $event->eventTime()->instant()->format(self::TIMESTAMP_FORMAT),
                'type' => $event->type()->value,
                'content_text' => $event->text()->toString(),
                'details' => $event->details()?->toJson(),
                'stored_at' => $storedAt->setTimezone(new DateTimeZone('UTC'))->format(self::TIMESTAMP_FORMAT),
            ]);
        } catch (DbalException $error) {
            throw $this->translate($error);
        }

        return 1 === $affected ? StoreOutcome::Stored : StoreOutcome::Duplicate;
    }

    public function findAfter(RunId $runId, int $afterSequence, int $limit): array
    {
        try {
            $rows = $this->connection->fetchAllAssociative(self::SELECT_AFTER, [
                'run_id' => $runId->toString(),
                'after_sequence' => $afterSequence,
                'limit' => $limit,
            ]);
        } catch (DbalException $error) {
            throw $this->translate($error);
        }

        return array_map($this->hydrate(...), $rows);
    }

    /** The failed connection is closed so that the next call opens a fresh one. */
    private function translate(Throwable $error): EventNotStorable|EventStoreUnavailable
    {
        if ($error instanceof DriverException && str_starts_with((string) $error->getSQLState(), self::SQLSTATE_DATA_EXCEPTION_CLASS)) {
            return EventNotStorable::causedBy($error);
        }
        $this->connection->close();

        return EventStoreUnavailable::causedBy($error);
    }

    /** @param array<string, mixed> $row */
    private function hydrate(array $row): StrategyEvent
    {
        $details = $row['details'] ?? null;

        return new StrategyEvent(
            EventId::fromString(self::text($row['event_id'])),
            RunId::fromString(self::text($row['run_id'])),
            StrategyId::fromString(self::text($row['strategy_id'])),
            Sequence::of((int) self::text($row['sequence'])),
            EventTime::fromInstant(new DateTimeImmutable(self::text($row['event_time']), new DateTimeZone('UTC'))),
            EventType::fromString(self::text($row['type'])),
            EventText::fromString(self::text($row['content_text'])),
            is_string($details) ? EventDetails::fromStoredJson($details) : null,
        );
    }

    private static function text(mixed $value): string
    {
        return is_scalar($value) ? (string) $value : '';
    }
}
