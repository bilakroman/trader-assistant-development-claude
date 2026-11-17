<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

/** Counts the state changes of one run: 1 at creation, plus 1 per change. */
final readonly class StateVersion
{
    private function __construct(private int $value)
    {
    }

    public static function first(): self
    {
        return new self(1);
    }

    public static function fromInt(int $value): self
    {
        if ($value < 1) {
            throw InvalidRunValue::because('a state version starts at 1');
        }

        return new self($value);
    }

    public function next(): self
    {
        return new self($this->value + 1);
    }

    public function toInt(): int
    {
        return $this->value;
    }
}
