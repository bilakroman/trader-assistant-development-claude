<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

/** The order in which publishers were called. */
final class PublishLog
{
    /** @var list<string> */
    private array $entries = [];

    public function add(string $entry): void
    {
        $this->entries[] = $entry;
    }

    /** @return list<string> */
    public function entries(): array
    {
        return $this->entries;
    }
}
