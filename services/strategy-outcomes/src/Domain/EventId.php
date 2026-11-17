<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

/** Identity of a strategy event: a UUID in canonical text form, normalised to lower case. */
final readonly class EventId
{
    private const PATTERN = '/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/D';

    private function __construct(private string $value)
    {
    }

    public static function fromString(string $value): self
    {
        $normalised = strtolower($value);
        if (1 !== preg_match(self::PATTERN, $normalised)) {
            throw InvalidStrategyEvent::because('event_id must be a UUID');
        }

        return new self($normalised);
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
