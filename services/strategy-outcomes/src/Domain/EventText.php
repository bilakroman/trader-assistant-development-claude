<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

/** The text of an event: at most 500 characters. */
final readonly class EventText
{
    private const MAX_LENGTH = 500;

    private function __construct(private string $value)
    {
    }

    public static function fromString(string $value): self
    {
        if (!mb_check_encoding($value, 'UTF-8')) {
            throw InvalidStrategyEvent::because('content.text must be valid UTF-8');
        }
        // PostgreSQL text cannot hold NUL, and the driver would silently cut the value there.
        if (str_contains($value, "\0")) {
            throw InvalidStrategyEvent::because('content.text must not contain NUL');
        }
        if (mb_strlen($value, 'UTF-8') > self::MAX_LENGTH) {
            throw InvalidStrategyEvent::because('content.text is longer than 500 characters');
        }

        return new self($value);
    }

    public function toString(): string
    {
        return $this->value;
    }
}
