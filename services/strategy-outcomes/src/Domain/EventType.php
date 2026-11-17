<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

/** Kinds of strategy events. Types a consumer cannot draw are still kept and listed. */
enum EventType: string
{
    case Buy = 'BUY';
    case Sell = 'SELL';
    case Marker = 'MARKER';
    case Message = 'MESSAGE';

    public static function fromString(string $value): self
    {
        return self::tryFrom($value) ?? throw InvalidStrategyEvent::because('type is not a known event type');
    }
}
