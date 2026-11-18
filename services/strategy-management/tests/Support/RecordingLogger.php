<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use Psr\Log\AbstractLogger;
use Stringable;

/** Test double of the PSR-3 logger: remembers what was logged. */
final class RecordingLogger extends AbstractLogger
{
    /** @var list<array{level: string, message: string, context: array<mixed>}> */
    private array $records = [];

    public function log($level, string|Stringable $message, array $context = []): void
    {
        $this->records[] = ['level' => (string) $level, 'message' => (string) $message, 'context' => $context];
    }

    /** @return list<array{level: string, message: string, context: array<mixed>}> */
    public function recordsAt(string $level): array
    {
        return array_values(array_filter($this->records, static fn (array $record): bool => $record['level'] === $level));
    }
}
