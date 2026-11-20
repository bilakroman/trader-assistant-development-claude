<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

/** Strategy identifier: lowercase words joined by hyphens. */
final readonly class StrategyId
{
    private const PATTERN = '/^[a-z0-9]+(-[a-z0-9]+)*$/D';

    private function __construct(private string $value)
    {
    }

    public static function fromString(string $value): self
    {
        if (1 !== preg_match(self::PATTERN, $value)) {
            throw InvalidStrategyEvent::because('strategy_id must be lowercase words joined by hyphens');
        }

        return new self($value);
    }

    public function toString(): string
    {
        return $this->value;
    }
}
