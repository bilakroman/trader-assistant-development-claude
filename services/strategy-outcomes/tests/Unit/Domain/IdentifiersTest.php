<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Domain;

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Domain\EventId;
use StrategyOutcomes\Domain\InvalidStrategyEvent;
use StrategyOutcomes\Domain\RunId;
use StrategyOutcomes\Domain\Sequence;
use StrategyOutcomes\Domain\StrategyId;

final class IdentifiersTest extends TestCase
{
    public function testRunIdIsNormalisedToLowerCase(): void
    {
        $runId = RunId::fromString('3FA85F64-5717-4562-B3FC-2C963F66AFA6');

        self::assertSame('3fa85f64-5717-4562-b3fc-2c963f66afa6', $runId->toString());
    }

    public function testRunIdsWithTheSameValueAreEqual(): void
    {
        $first = RunId::fromString('3fa85f64-5717-4562-b3fc-2c963f66afa6');
        $second = RunId::fromString('3FA85F64-5717-4562-B3FC-2C963F66AFA6');

        self::assertTrue($first->equals($second));
    }

    public function testEventIdsWithDifferentValuesAreNotEqual(): void
    {
        $first = EventId::fromString('7c9e6679-7425-50de-944b-e07fc1f90ae7');
        $second = EventId::fromString('7c9e6679-7425-50de-944b-e07fc1f90ae8');

        self::assertFalse($first->equals($second));
    }

    #[DataProvider('notUuids')]
    public function testRunIdRejectsWhatIsNotAUuid(string $value): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        RunId::fromString($value);
    }

    #[DataProvider('notUuids')]
    public function testEventIdRejectsWhatIsNotAUuid(string $value): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        EventId::fromString($value);
    }

    /** @return iterable<string, array{string}> */
    public static function notUuids(): iterable
    {
        yield 'empty' => [''];
        yield 'too short' => ['3fa85f64-5717-4562-b3fc'];
        yield 'no hyphens' => ['3fa85f6457174562b3fc2c963f66afa6'];
        yield 'not hex' => ['3fa85f64-5717-4562-b3fc-2c963f66afzz'];
        yield 'trailing text' => ["3fa85f64-5717-4562-b3fc-2c963f66afa6\n"];
    }

    public function testSequenceStartsAtOne(): void
    {
        self::assertSame(1, Sequence::of(1)->toInt());
    }

    #[DataProvider('invalidSequences')]
    public function testSequenceRejectsValuesBelowOne(int $value): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        Sequence::of($value);
    }

    /** @return iterable<string, array{int}> */
    public static function invalidSequences(): iterable
    {
        yield 'zero' => [0];
        yield 'negative' => [-5];
    }

    public function testStrategyIdAcceptsLowercaseWordsJoinedByHyphens(): void
    {
        self::assertSame('every-fifth-candle', StrategyId::fromString('every-fifth-candle')->toString());
    }

    #[DataProvider('invalidStrategyIds')]
    public function testStrategyIdRejectsOtherShapes(string $value): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        StrategyId::fromString($value);
    }

    /** @return iterable<string, array{string}> */
    public static function invalidStrategyIds(): iterable
    {
        yield 'empty' => [''];
        yield 'upper case' => ['Every-Fifth'];
        yield 'leading hyphen' => ['-every'];
        yield 'double hyphen' => ['every--fifth'];
        yield 'underscore' => ['every_fifth'];
    }
}
