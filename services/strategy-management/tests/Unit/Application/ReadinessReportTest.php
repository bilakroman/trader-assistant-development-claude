<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\ReadinessCheck;
use StrategyManagement\Application\ReadinessReport;

final class ReadinessReportTest extends TestCase
{
    public function testReadyWhenEveryCheckIsReady(): void
    {
        $report = ReadinessReport::of([$this->check('database', true), $this->check('kafka', true)]);

        self::assertTrue($report->isReady());
        self::assertSame(['status' => 'ok', 'checks' => ['database' => 'ok', 'kafka' => 'ok']], $report->toBody());
    }

    public function testNotReadyWhenOneCheckFails(): void
    {
        $report = ReadinessReport::of([$this->check('database', true), $this->check('kafka', false)]);

        self::assertFalse($report->isReady());
        self::assertSame(['status' => 'unavailable', 'checks' => ['database' => 'ok', 'kafka' => 'unavailable']], $report->toBody());
    }

    private function check(string $name, bool $ready): ReadinessCheck
    {
        return new class($name, $ready) implements ReadinessCheck {
            public function __construct(private readonly string $name, private readonly bool $ready)
            {
            }

            public function name(): string
            {
                return $this->name;
            }

            public function isReady(): bool
            {
                return $this->ready;
            }
        };
    }
}
