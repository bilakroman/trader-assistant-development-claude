<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

/** Candle duration named in event details: the timeframe enum of common.schema.json, in contract order. */
enum Timeframe: string
{
    case M1 = 'M1';
    case M3 = 'M3';
    case M5 = 'M5';
    case M15 = 'M15';
    case H1 = 'H1';

    public static function isCode(mixed $value): bool
    {
        return is_string($value) && null !== self::tryFrom($value);
    }
}
