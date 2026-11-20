<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\RunNotFound;
use StrategyManagement\Application\RunStoreUnavailable;
use StrategyManagement\Domain\InvalidRunValue;

final class QueryRunsTest extends TestCase
{
    public function testLatestIsNullBeforeTheFirstRun(): void
    {
        self::assertNull((new Fixture())->getLatestRun->execute());
    }

    public function testLatestIsTheMostRecentlyCreatedRunEvenWhenTerminal(): void
    {
        $fixture = new Fixture();
        $first = $fixture->startedRunId();
        $fixture->stopRun->execute($first);
        $stopped = $fixture->run($first);
        $stopped->markStopped(null, $fixture->clock->now());
        $fixture->runs->save($stopped);
        $second = $fixture->startRun->execute('EURUSD')->runId->toString();
        $secondRun = $fixture->run($second);
        $secondRun->markFailed(null, $fixture->clock->now());
        $fixture->runs->save($secondRun);

        $latest = $fixture->getLatestRun->execute();

        self::assertNotNull($latest);
        self::assertSame($second, $latest->runId->toString());
    }

    public function testGetReturnsTheRun(): void
    {
        $fixture = new Fixture();
        $runId = $fixture->startedRunId();

        self::assertSame($runId, $fixture->getRun->execute($runId)->runId->toString());
    }

    public function testGetOfAnUnknownRunIsNotFound(): void
    {
        $this->expectException(RunNotFound::class);

        (new Fixture())->getRun->execute('6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11');
    }

    public function testGetOfAMalformedIdIsRefused(): void
    {
        $this->expectException(InvalidRunValue::class);

        (new Fixture())->getRun->execute('latest');
    }

    public function testQueriesSurfaceADatabaseOutage(): void
    {
        $fixture = new Fixture();
        $fixture->database->unavailable = true;

        $this->expectException(RunStoreUnavailable::class);

        $fixture->getLatestRun->execute();
    }
}
