<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

/** Position of an event within its run: starts at 1. */
final readonly class Sequence
{
    private function __construct(private int $value)
    {
    }

    public static function of(int $value): self
    {
        if ($value < 1) {
            throw InvalidStrategyEvent::because('sequence must be at least 1');
        }

        return new self($value);
    }

    public function toInt(): int
    {
        return $this->value;
    }
}
