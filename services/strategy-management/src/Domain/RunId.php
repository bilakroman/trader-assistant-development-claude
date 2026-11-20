<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

/** Identity of a run: a UUID. Also the namespace of the UUIDv5 values derived for the run (message ids). */
final readonly class RunId
{
    private const PATTERN = '/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/D';
    private const VERSION_5 = 0x50;

    private function __construct(private string $value)
    {
    }

    public static function fromString(string $value): self
    {
        $normalised = strtolower($value);
        if (1 !== preg_match(self::PATTERN, $normalised)) {
            throw InvalidRunValue::because('a run id must be a UUID');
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

    /** UUIDv5 (RFC 4122) of `$name` in the namespace of this run. */
    public function deriveUuid(string $name): string
    {
        $hash = sha1((string) hex2bin(str_replace('-', '', $this->value)).$name, true);
        $bytes = substr($hash, 0, 16);
        $bytes[6] = chr((ord($bytes[6]) & 0x0F) | self::VERSION_5);
        $bytes[8] = chr((ord($bytes[8]) & 0x3F) | 0x80);
        $hex = bin2hex($bytes);

        return sprintf('%s-%s-%s-%s-%s', substr($hex, 0, 8), substr($hex, 8, 4), substr($hex, 12, 4), substr($hex, 16, 4), substr($hex, 20, 12));
    }
}
