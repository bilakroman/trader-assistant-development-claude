<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Worker;

use Psr\Log\LoggerInterface;
use StrategyManagement\Application\Clock;
use StrategyManagement\Application\ConsumeExecutorStatuses;
use StrategyManagement\Application\ExpireStartingRuns;
use StrategyManagement\Application\InfrastructureUnavailable;
use StrategyManagement\Application\RelayOutbox;
use StrategyManagement\Application\RetryBackoff;
use StrategyManagement\Application\ShutdownSignal;

/**
 * The worker's single thread: relays the outbox, takes executor statuses, fails starting runs that timed out, and
 * answers health and metrics requests in between. A failing dependency is logged and retried with a growing pause;
 * the other steps continue.
 */
final class WorkerLoop
{
    private const IDLE_WAIT_SECONDS = 0.1;
    private const SLICE_SECONDS = 0.1;
    private const MAINTENANCE_INTERVAL_SECONDS = 5;

    private int $failures = 0;
    private ?int $maintainedAt = null;

    public function __construct(
        private readonly RelayOutbox $relay,
        private readonly ConsumeExecutorStatuses $statuses,
        private readonly ExpireStartingRuns $expire,
        private readonly WorkerHttpServer $server,
        private readonly ShutdownSignal $shutdown,
        private readonly Clock $clock,
        private readonly RetryBackoff $backoff,
        private readonly LoggerInterface $logger,
    ) {
    }

    public function run(): void
    {
        while (!$this->shutdown->isRequested()) {
            $this->iterate();
        }
    }

    public function iterate(): void
    {
        $busy = false;
        $failed = false;
        foreach ([$this->relayStep(...), $this->statusStep(...), $this->maintenanceStep(...)] as $step) {
            try {
                $busy = $step() || $busy;
            } catch (InfrastructureUnavailable $error) {
                $failed = true;
                $this->logger->warning('a dependency is unavailable, will retry', ['reason' => $error->getMessage()]);
            }
        }
        if ($failed) {
            $this->wait($this->backoff->delayAfter(++$this->failures));

            return;
        }
        $this->failures = 0;
        $this->server->serve($busy ? 0.0 : self::IDLE_WAIT_SECONDS);
    }

    private function relayStep(): bool
    {
        return $this->relay->execute() > 0;
    }

    private function statusStep(): bool
    {
        return $this->statuses->tick();
    }

    private function maintenanceStep(): bool
    {
        $now = $this->clock->now()->getTimestamp();
        if (null !== $this->maintainedAt && $now - $this->maintainedAt < self::MAINTENANCE_INTERVAL_SECONDS) {
            return false;
        }
        $this->maintainedAt = $now;
        $this->relay->reportPending();

        return $this->expire->execute() > 0;
    }

    /** Waits while still answering health and metrics requests. */
    private function wait(float $seconds): void
    {
        $deadline = (float) $this->clock->now()->format('U.u') + $seconds;
        while (!$this->shutdown->isRequested() && ($remaining = $deadline - (float) $this->clock->now()->format('U.u')) > 0.0) {
            $this->server->serve(min(self::SLICE_SECONDS, $remaining));
        }
    }
}
