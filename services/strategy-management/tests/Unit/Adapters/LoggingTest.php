<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Adapters;

use DateTimeImmutable;
use Monolog\Level;
use Monolog\Logger;
use Monolog\LogRecord;
use PHPUnit\Framework\TestCase;
use RuntimeException;
use StrategyManagement\Adapters\Config\ConfigurationError;
use StrategyManagement\Adapters\Config\Environment;
use StrategyManagement\Adapters\Logging\CorrelationContext;
use StrategyManagement\Adapters\Logging\CorrelationProcessor;
use StrategyManagement\Adapters\Logging\JsonLineFormatter;
use StrategyManagement\Adapters\Logging\LoggerFactory;

final class LoggingTest extends TestCase
{
    public function testALineIsOneJsonObjectWithTheRequiredFields(): void
    {
        $record = new LogRecord(new DateTimeImmutable('2026-11-13T10:00:00.123+00:00'), 'app', Level::Warning, 'store down', ['attempt' => 2]);

        $line = (new JsonLineFormatter('strategy-management-worker'))->format($record);

        self::assertStringEndsWith("\n", $line);
        self::assertSame(
            ['timestamp' => '2026-11-13T10:00:00.123Z', 'level' => 'warning', 'service' => 'strategy-management-worker', 'message' => 'store down', 'attempt' => 2],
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

    public function testTheApplicationLoggerFollowsTheConfiguredLevel(): void
    {
        $logger = LoggerFactory::create(new Environment(['LOG_LEVEL' => 'debug']), new CorrelationContext());

        self::assertInstanceOf(Logger::class, $logger);
        self::assertTrue($logger->isHandling(Level::Debug));
    }

    public function testTheFrameworkLoggerNeverLogsRoutineMessages(): void
    {
        $logger = LoggerFactory::createForFramework(new Environment(['LOG_LEVEL' => 'info']), new CorrelationContext());

        self::assertInstanceOf(Logger::class, $logger);
        self::assertFalse($logger->isHandling(Level::Info));
        self::assertTrue($logger->isHandling(Level::Warning));
    }

    public function testTheFrameworkLoggerKeepsAStricterConfiguredLevel(): void
    {
        $logger = LoggerFactory::createForFramework(new Environment(['LOG_LEVEL' => 'error']), new CorrelationContext());

        self::assertInstanceOf(Logger::class, $logger);
        self::assertFalse($logger->isHandling(Level::Warning));
    }

    public function testAnUnknownLogLevelFailsFast(): void
    {
        $this->expectException(ConfigurationError::class);

        LoggerFactory::create(new Environment(['LOG_LEVEL' => 'chatty']), new CorrelationContext());
    }
}
