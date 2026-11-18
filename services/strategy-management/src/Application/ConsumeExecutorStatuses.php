<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use Psr\Log\LoggerInterface;
use Throwable;

/**
 * Takes one executor message at a time from the status queue and acknowledges it only after it is fully processed.
 * A message that violates the schema is dead-lettered and logged. A message that fails because the database is
 * unavailable is retried after a delay (1 s, doubling); after 5 attempts it is dead-lettered.
 */
final class ConsumeExecutorStatuses
{
    public const MAX_ATTEMPTS = 5;

    private ?StatusDelivery $inFlight = null;
    private int $attempts = 0;
    private ?float $retryAt = null;

    public function __construct(
        private readonly StatusQueue $queue,
        private readonly ExecutorMessageParser $parser,
        private readonly ApplyExecutorStatus $applyStatus,
        private readonly HandleExecutorStarted $handleStarted,
        private readonly RetryBackoff $backoff,
        private readonly Clock $clock,
        private readonly LoggerInterface $logger,
    ) {
    }

    /**
     * @return bool whether a message was taken up
     *
     * @throws MessagingUnavailable
     */
    public function tick(): bool
    {
        try {
            return $this->step();
        } catch (MessagingUnavailable $error) {
            // The unacknowledged message returns to the queue when the connection is gone.
            $this->forget();
            throw $error;
        }
    }

    private function step(): bool
    {
        if (null === $this->inFlight) {
            $this->inFlight = $this->queue->fetch();
            $this->attempts = 0;
            $this->retryAt = null;
            if (null === $this->inFlight) {
                return false;
            }
        }
        if (null !== $this->retryAt && $this->seconds() < $this->retryAt) {
            return false;
        }
        $delivery = $this->inFlight;
        try {
            $message = $this->parser->parse($delivery->body());
        } catch (InvalidExecutorMessage $error) {
            $this->logger->error('executor message rejected', ['message_id' => $this->parser->identifierOf($delivery->body()), 'reason' => $error->getMessage()]);

            return $this->deadLetter($delivery);
        }
        try {
            $this->handle($message);
        } catch (RunStoreUnavailable $error) {
            return $this->retryLater($delivery, $message, $error);
        } catch (MessagingUnavailable $error) {
            throw $error;
        } catch (Throwable $error) {
            $this->logger->error('executor message could not be processed and is dead-lettered', ['message_id' => $message->messageId(), 'reason' => $error->getMessage()]);

            return $this->deadLetter($delivery);
        }
        $this->queue->acknowledge($delivery);
        $this->forget();

        return true;
    }

    private function handle(ExecutorMessage $message): void
    {
        $this->logger->info('executor message received', ['message_id' => $message->messageId(), 'type' => $message instanceof ExecutorStatus ? 'run.status' : 'executor.started']);
        if ($message instanceof ExecutorStatus) {
            $this->applyStatus->execute($message);

            return;
        }
        $this->handleStarted->execute();
    }

    private function retryLater(StatusDelivery $delivery, ExecutorMessage $message, RunStoreUnavailable $error): bool
    {
        ++$this->attempts;
        if ($this->attempts >= self::MAX_ATTEMPTS) {
            $this->logger->error('executor message dead-lettered after repeated failures', ['message_id' => $message->messageId(), 'attempts' => $this->attempts, 'reason' => $error->getMessage()]);

            return $this->deadLetter($delivery);
        }
        $delay = $this->backoff->delayAfter($this->attempts);
        $this->retryAt = $this->seconds() + $delay;
        $this->logger->warning('executor message will be retried', ['message_id' => $message->messageId(), 'attempt' => $this->attempts, 'delay_seconds' => $delay, 'reason' => $error->getMessage()]);

        return true;
    }

    private function deadLetter(StatusDelivery $delivery): bool
    {
        $this->queue->deadLetter($delivery);
        $this->forget();

        return true;
    }

    private function forget(): void
    {
        $this->inFlight = null;
        $this->attempts = 0;
        $this->retryAt = null;
    }

    private function seconds(): float
    {
        return (float) $this->clock->now()->format('U.u');
    }
}
