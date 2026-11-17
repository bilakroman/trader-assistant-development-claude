<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Persistence;

use Doctrine\DBAL\Connection;
use Doctrine\DBAL\ParameterType;
use StrategyManagement\Application\Outbox;
use StrategyManagement\Application\OutboxEntry;
use StrategyManagement\Application\OutboxStore;
use StrategyManagement\Application\OutgoingDestination;
use StrategyManagement\Application\OutgoingMessage;

/** The `outbox` table: written by the use cases inside their transaction, read by the relay. */
final readonly class DbalOutbox implements Outbox, OutboxStore
{
    public function __construct(private Database $database)
    {
    }

    public function record(OutgoingMessage $message): void
    {
        $this->database->guard(fn (Connection $connection): int|string => $connection->executeStatement(
            'INSERT INTO outbox (destination, message_key, message_id, body) VALUES (:destination, :message_key, :message_id, :body)',
            [
                'destination' => $message->destination()->value,
                'message_key' => $message->key(),
                'message_id' => $message->messageId(),
                'body' => $message->body(),
            ],
        ));
    }

    public function oldestPending(int $limit): array
    {
        $rows = $this->database->guard(fn (Connection $connection): array => $connection->fetchAllAssociative(
            'SELECT sequence, destination, message_key, message_id, body FROM outbox WHERE sent_at IS NULL ORDER BY sequence LIMIT :limit',
            ['limit' => $limit],
            ['limit' => ParameterType::INTEGER],
        ));

        return array_map(static fn (array $row): OutboxEntry => new OutboxEntry(
            (int) $row['sequence'],
            new OutgoingMessage(OutgoingDestination::from((string) $row['destination']), (string) $row['message_key'], (string) $row['message_id'], (string) $row['body']),
        ), $rows);
    }

    public function markSent(int $sequence): void
    {
        $this->database->guard(fn (Connection $connection): int|string => $connection->executeStatement(
            'UPDATE outbox SET sent_at = now() WHERE sequence = :sequence AND sent_at IS NULL',
            ['sequence' => $sequence],
            ['sequence' => ParameterType::INTEGER],
        ));
    }

    public function pendingCount(): int
    {
        return (int) $this->database->guard(fn (Connection $connection): mixed => $connection->fetchOne('SELECT count(*) FROM outbox WHERE sent_at IS NULL'));
    }
}
