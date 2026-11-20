<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use StrategyManagement\Application\MessagingUnavailable;
use StrategyManagement\Application\StatusDelivery;
use StrategyManagement\Application\StatusQueue;

/** Test double of the status queue: hands out the scripted bodies and records acknowledgements. */
final class ScriptedStatusQueue implements StatusQueue
{
    /** @var list<int> */
    public array $acknowledged = [];
    /** @var list<int> */
    public array $deadLettered = [];
    public bool $unavailable = false;
    public bool $failAcknowledgements = false;
    /** @var list<StatusDelivery> */
    private array $waiting = [];
    private int $nextTag = 1;

    public function push(string $body): int
    {
        $this->waiting[] = new StatusDelivery($this->nextTag, $body);

        return $this->nextTag++;
    }

    public function fetch(): ?StatusDelivery
    {
        $this->requireAvailable();

        return array_shift($this->waiting);
    }

    public function acknowledge(StatusDelivery $delivery): void
    {
        $this->requireAvailable();
        if ($this->failAcknowledgements) {
            throw MessagingUnavailable::because('the connection was lost before the acknowledgement');
        }
        $this->acknowledged[] = $delivery->tag();
    }

    public function deadLetter(StatusDelivery $delivery): void
    {
        $this->requireAvailable();
        $this->deadLettered[] = $delivery->tag();
    }

    private function requireAvailable(): void
    {
        if ($this->unavailable) {
            throw MessagingUnavailable::because('the test queue is switched off');
        }
    }
}
