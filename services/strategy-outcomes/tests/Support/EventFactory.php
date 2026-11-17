<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use StrategyOutcomes\Domain\EventDetails;
use StrategyOutcomes\Domain\EventId;
use StrategyOutcomes\Domain\EventText;
use StrategyOutcomes\Domain\EventTime;
use StrategyOutcomes\Domain\EventType;
use StrategyOutcomes\Domain\RunId;
use StrategyOutcomes\Domain\Sequence;
use StrategyOutcomes\Domain\StrategyEvent;
use StrategyOutcomes\Domain\StrategyId;

/** Builds valid events and stream messages for tests. */
final class EventFactory
{
    public const RUN_ID = '3fa85f64-5717-4562-b3fc-2c963f66afa6';

    public static function event(int $sequence = 1, string $runId = self::RUN_ID, ?string $detailsJson = '{"instrument":"EURUSD","timeframe":"M1","price":"1.08371"}'): StrategyEvent
    {
        return new StrategyEvent(
            EventId::fromString(self::eventId($runId, $sequence)),
            RunId::fromString($runId),
            StrategyId::fromString('every-fifth-candle'),
            Sequence::of($sequence),
            EventTime::fromString('2026-01-05T05:04:00Z'),
            EventType::Marker,
            EventText::fromString((string) $sequence),
            null === $detailsJson ? null : EventDetails::fromStoredJson($detailsJson),
        );
    }

    /** The UUIDv5 of the run id and the decimal sequence, as `strategy-execution` derives it. */
    public static function eventId(string $runId, int $sequence): string
    {
        $hash = sha1((string) hex2bin(str_replace('-', '', $runId)).$sequence, true);
        $bytes = substr($hash, 0, 16);
        $bytes[6] = chr((ord($bytes[6]) & 0x0F) | 0x50);
        $bytes[8] = chr((ord($bytes[8]) & 0x3F) | 0x80);
        $hex = bin2hex($bytes);

        return sprintf('%s-%s-%s-%s-%s', substr($hex, 0, 8), substr($hex, 8, 4), substr($hex, 12, 4), substr($hex, 16, 4), substr($hex, 20, 12));
    }

    /** @param array<string, mixed> $payloadOverrides */
    public static function messageJson(int $sequence = 1, string $runId = self::RUN_ID, array $payloadOverrides = []): string
    {
        $eventId = self::eventId($runId, $sequence);
        $payload = array_replace([
            'event_id' => $eventId,
            'run_id' => $runId,
            'strategy_id' => 'every-fifth-candle',
            'sequence' => $sequence,
            'event_time' => '2026-01-05T05:04:00Z',
            'type' => 'MARKER',
            'content' => ['text' => (string) $sequence],
            'details' => ['instrument' => 'EURUSD', 'timeframe' => 'M1', 'price' => '1.08371'],
        ], $payloadOverrides);

        return json_encode([
            'message_id' => $eventId,
            'type' => 'strategy.event',
            'schema_version' => 1,
            'produced_at' => '2026-11-13T10:00:10.020Z',
            'producer' => 'strategy-execution',
            'payload' => $payload,
        ], JSON_THROW_ON_ERROR);
    }
}
