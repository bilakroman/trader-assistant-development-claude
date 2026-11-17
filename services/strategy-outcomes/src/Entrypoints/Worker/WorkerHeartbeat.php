<?php

declare(strict_types=1);

namespace StrategyOutcomes\Entrypoints\Worker;

use StrategyOutcomes\Application\Clock;
use StrategyOutcomes\Application\ConsumerMetrics;
use StrategyOutcomes\Application\EventStream;
use StrategyOutcomes\Application\Heartbeat;

/** Between two polls of the consumer: answers waiting health and metrics requests and refreshes the lag gauge. */
final class WorkerHeartbeat implements Heartbeat
{
    private const LAG_INTERVAL_SECONDS = 10;

    private ?int $lagReadAt = null;

    public function __construct(
        private readonly WorkerHttpServer $server,
        private readonly EventStream $stream,
        private readonly ConsumerMetrics $metrics,
        private readonly Clock $clock,
    ) {
    }

    public function beat(): void
    {
        $this->server->serve(0.0);
        $now = $this->clock->now()->getTimestamp();
        if (null !== $this->lagReadAt && $now - $this->lagReadAt < self::LAG_INTERVAL_SECONDS) {
            return;
        }
        $this->lagReadAt = $now;
        $lag = $this->stream->lag();
        if (null !== $lag) {
            $this->metrics->consumerLag($lag);
        }
    }
}
