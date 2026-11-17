<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Adapters;

use DateTimeImmutable;
use Monolog\Level;
use Monolog\LogRecord;
use PHPUnit\Framework\TestCase;
use RuntimeException;
use StrategyOutcomes\Adapters\Logging\CorrelationContext;
use StrategyOutcomes\Adapters\Logging\CorrelationProcessor;
use StrategyOutcomes\Adapters\Logging\JsonLineFormatter;

final class LoggingTest extends TestCase
{
    public function testALineIsOneJsonObjectWithTheRequiredFields(): void
    {
        $record = new LogRecord(new DateTimeImmutable('2026-11-13T10:00:00.123+00:00'), 'app', Level::Warning, 'store down', ['attempt' => 2]);

        $line = (new JsonLineFormatter('strategy-outcomes-worker'))->format($record);

        self::assertStringEndsWith("\n", $line);
        self::assertSame(
            ['timestamp' => '2026-11-13T10:00:00.123Z', 'level' => 'warning', 'service' => 'strategy-outcomes-worker', 'message' => 'store down', 'attempt' => 2],
            json_decode($line, true),
        );
    }

    public function testContextCannotOverwriteTheRequiredFields(): void
    {
        $record = new LogRecord(new DateTimeImmutable(), 'app', Level::Info, 'message', ['service' => 'spoof']);

        $decoded = json_decode((new JsonLineFormatter('real'))->format($record), true);

        self::assertSame('real', $decoded['service']);
        self::assertSame('spoof', $decoded['context_service']);
    }

    public function testAnExceptionInTheContextIsReducedToItsClassAndMessage(): void
    {
        $record = new LogRecord(new DateTimeImmutable(), 'app', Level::Error, 'failed', ['exception' => new RuntimeException('boom')]);

        $decoded = json_decode((new JsonLineFormatter('s'))->format($record), true);

        self::assertSame('RuntimeException: boom', $decoded['exception']);
    }

    public function testTheCorrelationIdOfTheRequestIsAddedWhenKnown(): void
    {
        $context = new CorrelationContext();
        $processor = new CorrelationProcessor($context);
        $record = new LogRecord(new DateTimeImmutable(), 'app', Level::Info, 'message');
        $context->begin('f8d9b6c7-2ade-4e3f-8b5c-6d7e8f9a0b12');

        $decoded = json_decode((new JsonLineFormatter('s'))->format($processor($record)), true);

        self::assertSame('f8d9b6c7-2ade-4e3f-8b5c-6d7e8f9a0b12', $decoded['correlation_id']);
    }

    public function testNoCorrelationIdIsLoggedOutsideARequest(): void
    {
        $context = new CorrelationContext();
        $context->begin('f8d9b6c7-2ade-4e3f-8b5c-6d7e8f9a0b12');
        $context->end();
        $record = new LogRecord(new DateTimeImmutable(), 'app', Level::Info, 'message');

        $decoded = json_decode((new JsonLineFormatter('s'))->format((new CorrelationProcessor($context))($record)), true);

        self::assertArrayNotHasKey('correlation_id', $decoded);
    }
}
