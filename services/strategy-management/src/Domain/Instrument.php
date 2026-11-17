<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

/** Instrument code: uppercase letters and digits, 3 to 12 characters, no separator. */
final readonly class Instrument
{
    private const PATTERN = '/^[A-Z0-9]{3,12}$/D';

    private function __construct(private string $value)
    {
    }

    public static function fromString(string $value): self
    {
        if (1 !== preg_match(self::PATTERN, $value)) {
            throw InvalidRunValue::because('an instrument is 3 to 12 uppercase letters or digits');
        }

        return new self($value);
    }

    public function toString(): string
    {
        return $this->value;
    }

    public function equals(self $other): bool
    {
        return $this->value === $other->value;
    }
}
