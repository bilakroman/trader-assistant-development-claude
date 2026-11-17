<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use Psr\Log\LoggerInterface;

/**
 * Delivers the outbox in commit order: one message at a time, each marked sent only after its broker confirmed it.
 * A message that is not confirmed stops the batch, so nothing overtakes it; delivery is at-least-once.
 */
final readonly class RelayOutbox
{
    private const BATCH_SIZE = 50;

    public function __construct(
        private OutboxStore $store,
        private CommandPublisher $commands,
        private RunStatePublisher $runStates,
        private RunMetrics $metrics,
        private LoggerInterface $logger,
    ) {
    }

    /**
     * @return int the number of messages delivered
     *
     * @throws InfrastructureUnavailable the first message that could not be delivered; later ones were not tried
     */
    public function execute(): int
    {
        $delivered = 0;
        try {
            foreach ($this->store->oldestPending(self::BATCH_SIZE) as $entry) {
                $this->deliver($entry->message());
                $this->store->markSent($entry->sequence());
                ++$delivered;
            }
        } finally {
            if ($delivered > 0) {
                $this->metrics->outboxPending($this->pendingCountOrZero());
            }
        }

        return $delivered;
    }

    /** Refreshes the pending gauge without delivering. @throws RunStoreUnavailable */
    public function reportPending(): void
    {
        $this->metrics->outboxPending($this->store->pendingCount());
    }

    private function deliver(OutgoingMessage $message): void
    {
        match ($message->destination()) {
            OutgoingDestination::ExecutorCommands => $this->commands->publish($message),
            OutgoingDestination::RunStates => $this->runStates->publish($message),
        };
        $this->logger->debug('outbox message delivered', ['destination' => $message->destination()->value, 'message_id' => $message->messageId()]);
    }

    private function pendingCountOrZero(): int
    {
        try {
            return $this->store->pendingCount();
        } catch (RunStoreUnavailable) {
            return 0;
        }
    }
}
