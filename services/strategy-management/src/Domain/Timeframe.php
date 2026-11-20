<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

/** Candle duration of a run. */
enum Timeframe: string
{
    case M1 = 'M1';
    case M5 = 'M5';
    case M15 = 'M15';
}
