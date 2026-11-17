<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Http;

/** Correlation ids are UUIDs: a valid one from the caller is kept, otherwise a new one is generated. */
final class CorrelationIds
{
    private const PATTERN = '/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/D';
    private const UUID_VERSION_4 = 0x40;

    public function acceptOrGenerate(?string $supplied): string
    {
        $candidate = null === $supplied ? '' : strtolower($supplied);

        return 1 === preg_match(self::PATTERN, $candidate) ? $candidate : $this->generate();
    }

    private function generate(): string
    {
        $bytes = random_bytes(16);
        $bytes[6] = chr((ord($bytes[6]) & 0x0F) | self::UUID_VERSION_4);
        $bytes[8] = chr((ord($bytes[8]) & 0x3F) | 0x80);
        $hex = bin2hex($bytes);

        return sprintf('%s-%s-%s-%s-%s', substr($hex, 0, 8), substr($hex, 8, 4), substr($hex, 12, 4), substr($hex, 16, 4), substr($hex, 20, 12));
    }
}
