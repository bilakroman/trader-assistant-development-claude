<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Domain;

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Domain\EventDetails;
use StrategyOutcomes\Domain\InvalidStrategyEvent;
use StrategyOutcomes\Tests\Support\ContractSchemas;

final class EventDetailsTest extends TestCase
{
    public function testUnknownAttributesAreKeptAsReceived(): void
    {
        $json = '{"instrument":"EURUSD","note":"é/ü","nested":{"a":[1,2.0,null,true],"empty":{}},"list":[],"future_flag":false}';

        $details = EventDetails::fromStoredJson($json);

        self::assertSame($json, $details->toJson());
    }

    public function testDetailsAreHandedOutAsADecodedObject(): void
    {
        $details = EventDetails::fromStoredJson('{"price":"1.5","extra":{"k":1}}');

        self::assertSame('{"price":"1.5","extra":{"k":1}}', json_encode($details->toObject()));
    }

    #[DataProvider('contractTimeframes')]
    public function testEveryContractTimeframeIsAccepted(string $timeframe): void
    {
        $json = '{"instrument":"EURUSD","timeframe":"'.$timeframe.'"}';

        self::assertSame($json, EventDetails::fromStoredJson($json)->toJson());
    }

    /** @return iterable<string, array{string}> */
    public static function contractTimeframes(): iterable
    {
        foreach ((new ContractSchemas())->timeframes() as $timeframe) {
            yield $timeframe => [$timeframe];
        }
    }

    #[DataProvider('invalidAttributes')]
    public function testKnownAttributesAreValidated(string $json): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        EventDetails::fromStoredJson($json);
    }

    /** @return iterable<string, array{string}> */
    public static function invalidAttributes(): iterable
    {
        yield 'lower case instrument' => ['{"instrument":"eurusd"}'];
        yield 'instrument not a string' => ['{"instrument":5}'];
        yield 'unknown timeframe' => ['{"timeframe":"H4"}'];
        yield 'timeframe M2, not in the contract' => ['{"timeframe":"M2"}'];
        yield 'timeframe not a string' => ['{"timeframe":3}'];
        yield 'numeric price' => ['{"price":1.08}'];
        yield 'price with exponent' => ['{"price":"1e3"}'];
        yield 'stop loss not a decimal' => ['{"stop_loss":"abc"}'];
        yield 'take profit null' => ['{"take_profit":null}'];
    }

    public function testStoredDetailsMustBeAJsonObject(): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        EventDetails::fromStoredJson('[1,2]');
    }

    public function testStoredDetailsMustBeValidJson(): void
    {
        $this->expectException(InvalidStrategyEvent::class);

        EventDetails::fromStoredJson('{broken');
    }
}
