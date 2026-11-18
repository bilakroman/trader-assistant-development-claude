<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Persistence;

use StrategyManagement\Application\IdGenerator;

/** Random version 4 UUIDs. */
final class UuidIdGenerator implements IdGenerator
{
    private const VERSION_4 = 0x40;

    public function newId(): string
    {
        $bytes = random_bytes(16);
        $bytes[6] = chr((ord($bytes[6]) & 0x0F) | self::VERSION_4);
        $bytes[8] = chr((ord($bytes[8]) & 0x3F) | 0x80);
        $hex = bin2hex($bytes);

        return sprintf('%s-%s-%s-%s-%s', substr($hex, 0, 8), substr($hex, 8, 4), substr($hex, 12, 4), substr($hex, 16, 4), substr($hex, 20, 12));
    }
}
