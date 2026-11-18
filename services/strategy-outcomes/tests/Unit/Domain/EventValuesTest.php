<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Domain;

use DateTimeImmutable;
use DateTimeZone;
use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Domain\EventText;
use StrategyOutcomes\Domain\EventTime;
use StrategyOutcomes\Domain\EventType;
use StrategyOutcomes\Domain\InvalidStrategyEvent;

final class EventValuesTest extends TestCase
{
    #[DataProvider('knownTypes')]
    public function testEventTypeParsesTheFourKnownTypes(string $value): void
    {
        self::assertSame($value, EventType::fromString($value)->value);
    }

    /** @return iterable<string, array{string}> */
    public static function knownTypes(): iterable
    {
        foreach (['BUY', 'SELL', 'MARKER', 'MESSAGE'] as $type) {
            yield $type => [$type];
        }
    }

    public function testEventTypeRejectsAnUnknownType(): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        EventType::fromString('marker');
    }

    public function testEventTextKeepsFiveHundredCharactersOfMultibyteText(): void
    {
        $text = str_repeat('é', 500);

        self::assertSame($text, EventText::fromString($text)->toString());
    }

    public function testEventTextRejectsMoreThanFiveHundredCharacters(): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        EventText::fromString(str_repeat('é', 501));
    }

    public function testEventTextRejectsInvalidUtf8(): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        EventText::fromString("bad \xB1 byte");
    }

    public function testEventTextRejectsNul(): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        EventText::fromString("nul \0 byte");
    }

    public function testEventTimeKeepsWholeSecondsWithoutAFraction(): void
    {
        self::assertSame('2026-01-05T05:04:00Z', EventTime::fromString('2026-01-05T05:04:00Z')->toString());
    }

    public function testEventTimeKeepsAFractionWithoutTrailingZeros(): void
    {
        self::assertSame('2026-01-05T05:04:00.12Z', EventTime::fromString('2026-01-05T05:04:00.120Z')->toString());
    }

    public function testEventTimeTruncatesBeyondMicroseconds(): void
    {
        self::assertSame('2026-01-05T05:04:00.123456Z', EventTime::fromString('2026-01-05T05:04:00.123456789Z')->toString());
    }

    public function testEventTimeFromAnInstantIsExpressedInUtc(): void
    {
        $instant = new DateTimeImmutable('2026-01-05T07:04:00', new DateTimeZone('Europe/Berlin'));

        self::assertSame('2026-01-05T06:04:00Z', EventTime::fromInstant($instant)->toString());
    }

    #[DataProvider('invalidTimes')]
    public function testEventTimeRejectsWhatIsNotAUtcInstant(string $value): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        EventTime::fromString($value);
    }

    /** @return iterable<string, array{string}> */
    public static function invalidTimes(): iterable
    {
        yield 'no zone' => ['2026-01-05T05:04:00'];
        yield 'offset instead of Z' => ['2026-01-05T05:04:00+00:00'];
        yield 'date only' => ['2026-01-05'];
        yield 'impossible day' => ['2026-02-30T05:04:00Z'];
        yield 'impossible hour' => ['2026-01-05T25:04:00Z'];
        yield 'text' => ['yesterday'];
    }
}
