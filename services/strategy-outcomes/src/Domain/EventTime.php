<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

use DateTimeImmutable;
use DateTimeZone;

/** Market time an event refers to: a UTC instant with the Z suffix, microsecond precision. */
final readonly class EventTime
{
    private const PATTERN = '/^(\d{4}-\d{2}-\d{2})T(\d{2}:\d{2}:\d{2})(?:\.(\d+))?Z$/D';
    private const MICROSECOND_DIGITS = 6;

    private function __construct(private DateTimeImmutable $instant)
    {
    }

    public static function fromString(string $value): self
    {
        if (1 !== preg_match(self::PATTERN, $value, $parts)) {
            throw InvalidStrategyEvent::because('event_time must be an RFC 3339 UTC instant with the Z suffix');
        }
        $fraction = str_pad(substr($parts[3] ?? '', 0, self::MICROSECOND_DIGITS), self::MICROSECOND_DIGITS, '0');
        $instant = DateTimeImmutable::createFromFormat(
            '!Y-m-d H:i:s.u',
            $parts[1].' '.$parts[2].'.'.$fraction,
            new DateTimeZone('UTC'),
        );
        $errors = DateTimeImmutable::getLastErrors();
        if (false === $instant || (false !== $errors && ($errors['warning_count'] > 0 || $errors['error_count'] > 0))) {
            throw InvalidStrategyEvent::because('event_time is not a valid instant');
        }

        return new self($instant);
    }

    public static function fromInstant(DateTimeImmutable $instant): self
    {
        return new self($instant->setTimezone(new DateTimeZone('UTC')));
    }

    public function instant(): DateTimeImmutable
    {
        return $this->instant;
    }

    /** Whole seconds without a fraction, otherwise the fraction without trailing zeros. */
    public function toString(): string
    {
        $fraction = rtrim($this->instant->format('u'), '0');

        return $this->instant->format('Y-m-d\TH:i:s').('' === $fraction ? '' : '.'.$fraction).'Z';
    }
}
