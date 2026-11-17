<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Application;

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use stdClass;
use StrategyOutcomes\Application\InvalidEventMessage;
use StrategyOutcomes\Application\StrategyEventMessageParser;
use StrategyOutcomes\Tests\Support\ContractSchemas;
use StrategyOutcomes\Tests\Support\EventFactory;

final class StrategyEventMessageParserTest extends TestCase
{
    public function testValidMessageBecomesAnEvent(): void
    {
        $event = (new StrategyEventMessageParser())->parse(EventFactory::messageJson(3));

        self::assertSame(3, $event->sequence()->toInt());
        self::assertSame(EventFactory::RUN_ID, $event->runId()->toString());
        self::assertSame('{"instrument":"EURUSD","timeframe":"M1","price":"1.08371"}', $event->details()?->toJson());
    }

    public function testTheMessagesOfTheContractExampleAreAccepted(): void
    {
        $example = (string) file_get_contents((getenv('CONTRACTS_DIR') ?: '/contracts').'/examples/strategy-event-message.marker.json');

        $event = (new StrategyEventMessageParser())->parse($example);

        self::assertSame('MARKER', $event->type()->value);
    }

    public function testMessagesWeAcceptValidateAgainstTheContractSchema(): void
    {
        $contracts = new ContractSchemas();
        $message = EventFactory::messageJson(2, EventFactory::RUN_ID, ['details' => ['future' => ['a' => [1, 2.5]], 'price' => '1.1']]);

        self::assertSame([], $contracts->errorsAgainstSchemaFile('strategy-event-message.schema.json', json_decode($message)));
        self::assertSame(2, (new StrategyEventMessageParser())->parse($message)->sequence()->toInt());
    }

    public function testEventWithoutDetailsIsAccepted(): void
    {
        $message = json_decode(EventFactory::messageJson(), true);
        unset($message['payload']['details']);

        $event = (new StrategyEventMessageParser())->parse(json_encode($message, JSON_THROW_ON_ERROR));

        self::assertNull($event->details());
    }

    public function testUnknownDetailsAreCarriedThrough(): void
    {
        $message = EventFactory::messageJson(1, EventFactory::RUN_ID, ['details' => ['risk' => ['r' => 1.5, 'tags' => ['a']], 'empty' => new stdClass()]]);

        $event = (new StrategyEventMessageParser())->parse($message);

        self::assertSame('{"risk":{"r":1.5,"tags":["a"]},"empty":{}}', $event->details()?->toJson());
    }

    #[DataProvider('brokenMessages')]
    public function testInvalidMessagesAreRejected(string $value): void
    {
        $this->expectException(InvalidEventMessage::class);

        (new StrategyEventMessageParser())->parse($value);
    }

    /** @return iterable<string, array{string}> */
    public static function brokenMessages(): iterable
    {
        yield 'empty' => [''];
        yield 'not json' => ['{nope'];
        yield 'json scalar' => ['42'];
        yield 'json list' => ['[]'];
        yield 'payload not an object' => [self::mutated(static function (array &$m): void {
            $m['payload'] = 'x';
        })];
        yield 'unknown message field' => [self::mutated(static function (array &$m): void {
            $m['extra'] = 1;
        })];
        yield 'missing producer' => [self::mutated(static function (array &$m): void {
            unset($m['producer']);
        })];
        yield 'wrong producer' => [self::mutated(static function (array &$m): void {
            $m['producer'] = 'someone-else';
        })];
        yield 'wrong message type' => [self::mutated(static function (array &$m): void {
            $m['type'] = 'candle.updated';
        })];
        yield 'wrong schema version' => [self::mutated(static function (array &$m): void {
            $m['schema_version'] = 2;
        })];
        yield 'produced_at without Z' => [self::mutated(static function (array &$m): void {
            $m['produced_at'] = '2026-11-13T10:00:10+01:00';
        })];
        yield 'message_id differs from event_id' => [self::mutated(static function (array &$m): void {
            $m['message_id'] = '00000000-0000-4000-8000-000000000000';
        })];
        yield 'unknown payload field' => [self::mutated(static function (array &$m): void {
            $m['payload']['surprise'] = true;
        })];
        yield 'missing sequence' => [self::mutated(static function (array &$m): void {
            unset($m['payload']['sequence']);
        })];
        yield 'sequence as text' => [self::mutated(static function (array &$m): void {
            $m['payload']['sequence'] = '1';
        })];
        yield 'sequence zero' => [self::mutated(static function (array &$m): void {
            $m['payload']['sequence'] = 0;
        })];
        yield 'run id not a uuid' => [self::mutated(static function (array &$m): void {
            $m['payload']['run_id'] = 'run-1';
        })];
        yield 'unknown type' => [self::mutated(static function (array &$m): void {
            $m['payload']['type'] = 'HOLD';
        })];
        yield 'content without text' => [self::mutated(static function (array &$m): void {
            $m['payload']['content'] = new stdClass();
        })];
        yield 'content with extra field' => [self::mutated(static function (array &$m): void {
            $m['payload']['content']['colour'] = 'red';
        })];
        yield 'text too long' => [self::mutated(static function (array &$m): void {
            $m['payload']['content']['text'] = str_repeat('a', 501);
        })];
        yield 'details a list' => [self::mutated(static function (array &$m): void {
            $m['payload']['details'] = [1];
        })];
        yield 'details price a number' => [self::mutated(static function (array &$m): void {
            $m['payload']['details'] = ['price' => 1.5];
        })];
        yield 'event time without Z' => [self::mutated(static function (array &$m): void {
            $m['payload']['event_time'] = '2026-01-05T05:04:00';
        })];
    }

    /** @param callable(array<string, mixed>&): void $change */
    private static function mutated(callable $change): string
    {
        $message = json_decode(EventFactory::messageJson(), true, 512, JSON_THROW_ON_ERROR);
        $change($message);

        return json_encode($message, JSON_THROW_ON_ERROR);
    }
}
