<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use StrategyOutcomes\Application\EventStream;
use StrategyOutcomes\Application\StreamFailure;
use StrategyOutcomes\Application\StreamMessage;

/** Test double of the stream port: hands out scripted messages, then asks the loop to stop. */
final class ScriptedEventStream implements EventStream
{
    /** @var list<StreamMessage> */
    private array $queue = [];
    /** @var list<int> */
    private array $committedOffsets = [];
    private int $nextOffset = 0;
    private bool $commitFails = false;

    public function __construct(private readonly SwitchableShutdown $shutdown)
    {
    }

    public function publish(?string $payload): void
    {
        $this->queue[] = new StreamMessage('strategy.events.v1', 0, $this->nextOffset++, $payload);
    }

    public function failCommits(): void
    {
        $this->commitFails = true;
    }

    public function next(int $timeoutMs): ?StreamMessage
    {
        if ([] === $this->queue) {
            $this->shutdown->request();

            return null;
        }

        return array_shift($this->queue);
    }

    public function commit(StreamMessage $message): void
    {
        if ($this->commitFails) {
            throw StreamFailure::because('illegal generation');
        }
        $this->committedOffsets[] = $message->offset();
    }

    public function isConnected(): bool
    {
        return true;
    }

    public function lag(): ?int
    {
        return null;
    }

    public function close(): void
    {
    }

    /** @return list<int> */
    public function committedOffsets(): array
    {
        return $this->committedOffsets;
    }
}
