<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use StrategyManagement\Domain\StrategyId;

/** The strategy ids the stack can run (`KNOWN_STRATEGY_IDS`). */
final readonly class KnownStrategies
{
    /** @param list<StrategyId> $ids */
    public function __construct(private array $ids)
    {
    }

    public function includes(StrategyId $candidate): bool
    {
        foreach ($this->ids as $id) {
            if ($id->toString() === $candidate->toString()) {
                return true;
            }
        }

        return false;
    }

    public function describe(): string
    {
        return implode(', ', array_map(static fn (StrategyId $id): string => $id->toString(), $this->ids));
    }
}
