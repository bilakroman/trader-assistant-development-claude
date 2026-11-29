<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

/** Candle duration of a run: the timeframe enum of common.schema.json, in contract order. */
enum Timeframe: string
{
    case M1 = 'M1';
    case M3 = 'M3';
    case M5 = 'M5';
    case M15 = 'M15';
    case H1 = 'H1';

    /** The accepted codes, for messages that name them. */
    public static function describeAll(): string
    {
        return implode(', ', array_map(static fn (self $timeframe): string => $timeframe->value, self::cases()));
    }
}
