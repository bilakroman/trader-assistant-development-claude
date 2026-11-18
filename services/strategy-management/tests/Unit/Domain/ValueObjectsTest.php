<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Domain;

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\InvalidRunValue;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\StateVersion;
use StrategyManagement\Domain\StrategyId;

final class ValueObjectsTest extends TestCase
{
    public function testRunIdKeepsAValidUuidInLowerCase(): void
    {
        self::assertSame('6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11', RunId::fromString('6F1C2A9E-3B7D-4C55-9A51-2D0F8E4B7C11')->toString());
    }

    #[DataProvider('invalidRunIds')]
    public function testRunIdRejectsAnythingButAUuid(string $value): void
    {
        $this->expectException(InvalidRunValue::class);

        RunId::fromString($value);
    }

    /** @return iterable<string, array{string}> */
    public static function invalidRunIds(): iterable
    {
        yield 'empty' => [''];
        yield 'latest' => ['latest'];
        yield 'too short' => ['6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c1'];
        yield 'trailing text' => ["6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11\n"];
    }

    public function testRunIdsAreEqualByValue(): void
    {
        self::assertTrue(RunId::fromString('6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11')->equals(RunId::fromString('6F1C2A9E-3B7D-4C55-9A51-2D0F8E4B7C11')));
        self::assertFalse(RunId::fromString('6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11')->equals(RunId::fromString('6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c12')));
    }

    public function testDerivedUuidIsTheRfc4122Version5OfTheNameInTheNamespaceOfTheRun(): void
    {
        // Reference value computed with Python's uuid.uuid5(UUID(run_id), "2"). The message_id of
        // contracts/examples/run-message.state-changed.json is not this value: see CR-T-I2-04-1.
        $messageId = RunId::fromString('6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11')->deriveUuid('2');

        self::assertSame('a6415b58-4c57-5314-ad66-ff88719ebcea', $messageId);
    }

    public function testDerivedUuidsDifferPerName(): void
    {
        $id = RunId::fromString('6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11');

        self::assertNotSame($id->deriveUuid('1'), $id->deriveUuid('2'));
    }

    #[DataProvider('invalidInstruments')]
    public function testInstrumentRejectsWhatTheContractRejects(string $value): void
    {
        $this->expectException(InvalidRunValue::class);

        Instrument::fromString($value);
    }

    /** @return iterable<string, array{string}> */
    public static function invalidInstruments(): iterable
    {
        yield 'lower case' => ['eurusd'];
        yield 'separator' => ['EUR/USD'];
        yield 'too short' => ['EU'];
        yield 'too long' => ['ABCDEFGHIJKLM'];
        yield 'trailing line break' => ["EURUSD\n"];
    }

    public function testInstrumentIsEqualByValue(): void
    {
        self::assertTrue(Instrument::fromString('EURUSD')->equals(Instrument::fromString('EURUSD')));
        self::assertFalse(Instrument::fromString('EURUSD')->equals(Instrument::fromString('GBPUSD')));
        self::assertSame('EURUSD', Instrument::fromString('EURUSD')->toString());
    }

    public function testStrategyIdIsLowercaseWordsJoinedByHyphens(): void
    {
        self::assertSame('every-fifth-candle', StrategyId::fromString('every-fifth-candle')->toString());
        $this->expectException(InvalidRunValue::class);

        StrategyId::fromString('Every_Fifth');
    }

    public function testStateVersionStartsAtOneAndGrowsByOne(): void
    {
        self::assertSame(1, StateVersion::first()->toInt());
        self::assertSame(2, StateVersion::first()->next()->toInt());
        self::assertSame(7, StateVersion::fromInt(7)->toInt());
    }

    public function testStateVersionBelowOneIsRejected(): void
    {
        $this->expectException(InvalidRunValue::class);

        StateVersion::fromInt(0);
    }

    public function testActiveAndTerminalStatesPartitionTheStates(): void
    {
        $active = array_filter(RunState::cases(), static fn (RunState $state): bool => $state->isActive());

        self::assertEqualsCanonicalizing([RunState::Starting, RunState::Running, RunState::Stopping], $active);
        foreach (RunState::cases() as $state) {
            self::assertSame(!$state->isActive(), $state->isTerminal());
        }
    }
}
