<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use RuntimeException;
use StrategyManagement\Application\Outbox;
use StrategyManagement\Application\OutboxEntry;
use StrategyManagement\Application\OutboxStore;
use StrategyManagement\Application\OutgoingDestination;
use StrategyManagement\Application\OutgoingMessage;

/** Test double of the outbox: written by the use cases, read by the relay. */
final class InMemoryOutbox implements Outbox, OutboxStore
{
    public ?int $failRecordingAfter = null;

    public function __construct(private readonly InMemoryDatabase $database)
    {
    }

    public function record(OutgoingMessage $message): void
    {
        $this->database->requireAvailable();
        if (null !== $this->failRecordingAfter && count($this->database->outbox) >= $this->failRecordingAfter) {
            throw new RuntimeException('the outbox write failed');
        }
        $this->database->outbox[] = new OutboxEntry($this->database->nextSequence++, $message);
    }

    public function oldestPending(int $limit): array
    {
        $this->database->requireAvailable();

        return array_slice(array_values(array_filter(
            $this->database->outbox,
            fn (OutboxEntry $entry): bool => !in_array($entry->sequence(), $this->database->sent, true),
        )), 0, $limit);
    }

    public function markSent(int $sequence): void
    {
        $this->database->requireAvailable();
        $this->database->sent[] = $sequence;
    }

    public function pendingCount(): int
    {
        return count($this->oldestPending(PHP_INT_MAX));
    }

    /** @return list<array<string, mixed>> the decoded bodies of every recorded message of a destination, in order */
    public function bodies(OutgoingDestination $destination): array
    {
        $bodies = [];
        foreach ($this->database->outbox as $entry) {
            if ($entry->message()->destination() === $destination) {
                $bodies[] = json_decode($entry->message()->body(), true, 512, JSON_THROW_ON_ERROR);
            }
        }

        return $bodies;
    }

    /** @return list<string> "type run_id" lines of the commands, in order */
    public function commandTypes(): array
    {
        return array_map(
            static fn (array $body): string => $body['type'].' '.$body['run_id'],
            $this->bodies(OutgoingDestination::ExecutorCommands),
        );
    }

    /** @return list<string> "state version" of every run.state_changed message, in order */
    public function stateChanges(): array
    {
        return array_map(
            static fn (array $body): string => $body['payload']['state'].' '.$body['payload']['state_version'],
            $this->bodies(OutgoingDestination::RunStates),
        );
    }
}
