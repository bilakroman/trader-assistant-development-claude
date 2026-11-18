<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use Psr\Log\LoggerInterface;
use StrategyOutcomes\Domain\StrategyEvent;

/**
 * The consume loop: parse, store, then commit the offset. An invalid message is logged and skipped; a store outage
 * pauses consumption on that message and retries it until it is stored (or the process is asked to stop).
 */
final readonly class ConsumeStrategyEvents
{
    private const POLL_TIMEOUT_MS = 200;

    public function __construct(
        private EventStream $stream,
        private StrategyEventMessageParser $parser,
        private StoreEvent $storeEvent,
        private RetryBackoff $backoff,
        private ConsumerMetrics $metrics,
        private Heartbeat $heartbeat,
        private Pauser $pauser,
        private ShutdownSignal $shutdown,
        private LoggerInterface $logger,
    ) {
    }

    /** @throws StreamFailure */
    public function run(): void
    {
        while (!$this->shutdown->isRequested()) {
            $this->heartbeat->beat();
            $message = $this->stream->next(self::POLL_TIMEOUT_MS);
            if (null !== $message) {
                $this->process($message);
            }
        }
    }

    private function process(StreamMessage $message): void
    {
        $event = $this->parse($message);
        if (null === $event || !$this->storeUntilDone($message, $event)) {
            return;
        }
        $this->commit($message);
    }

    private function parse(StreamMessage $message): ?StrategyEvent
    {
        try {
            return $this->parser->parse($message->payload() ?? '');
        } catch (InvalidEventMessage $error) {
            $this->logger->error('invalid strategy event message skipped', $this->position($message) + ['reason' => $error->getMessage()]);
            $this->commit($message);

            return null;
        }
    }

    /** @return bool true when the event is stored or skipped for good, false when the process was asked to stop first */
    private function storeUntilDone(StreamMessage $message, StrategyEvent $event): bool
    {
        for ($attempt = 1;; ++$attempt) {
            try {
                $this->recordOutcome($this->storeEvent->execute($event), $event);

                return true;
            } catch (EventNotStorable $error) {
                $this->logger->error('strategy event rejected by the store and skipped', $this->position($message) + ['reason' => $error->getMessage()]);

                return true;
            } catch (EventStoreUnavailable $error) {
                $delay = $this->backoff->delayAfter($attempt);
                $this->logger->warning('event store unavailable, consumption paused', $this->position($message) + ['attempt' => $attempt, 'retry_in_seconds' => $delay, 'reason' => $error->getMessage()]);
                $this->pauser->pause($delay);
                if ($this->shutdown->isRequested()) {
                    return false;
                }
            }
        }
    }

    private function recordOutcome(StoreOutcome $outcome, StrategyEvent $event): void
    {
        $identity = [
            'event_id' => $event->eventId()->toString(),
            'run_id' => $event->runId()->toString(),
            'sequence' => $event->sequence()->toInt(),
            'event_type' => $event->type()->value,
        ];
        match ($outcome) {
            StoreOutcome::Stored => $this->recordStored($identity),
            StoreOutcome::Duplicate => $this->recordDuplicate($identity),
        };
    }

    /** @param array<string, int|string> $identity */
    private function recordStored(array $identity): void
    {
        $this->metrics->eventStored();
        $this->logger->info('strategy event stored', $identity);
    }

    /** @param array<string, int|string> $identity */
    private function recordDuplicate(array $identity): void
    {
        $this->metrics->eventDuplicate();
        $this->logger->info('strategy event already stored, delivery ignored', $identity);
    }

    private function commit(StreamMessage $message): void
    {
        try {
            $this->stream->commit($message);
        } catch (StreamFailure $error) {
            $this->logger->warning('offset commit failed, the message may be delivered again', $this->position($message) + ['reason' => $error->getMessage()]);
        }
    }

    /** @return array{topic: string, partition: int, offset: int} */
    private function position(StreamMessage $message): array
    {
        return ['topic' => $message->topic(), 'partition' => $message->partition(), 'offset' => $message->offset()];
    }
}
