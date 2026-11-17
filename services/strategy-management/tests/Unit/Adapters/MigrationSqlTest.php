<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Adapters;

use PHPUnit\Framework\TestCase;

/** Guards the statements the database rules rest on; the behaviour itself is tested against PostgreSQL. */
final class MigrationSqlTest extends TestCase
{
    public function testAPartialUniqueIndexAllowsOnlyOneActiveRun(): void
    {
        $sql = (string) file_get_contents(dirname(__DIR__, 3).'/migrations/0001_create_runs_and_outbox.sql');

        self::assertMatchesRegularExpression("/CREATE UNIQUE INDEX runs_one_active ON runs \(\(1\)\) WHERE state IN \('starting', 'running', 'stopping'\)/", $sql);
    }

    public function testTheOutboxKeepsCommitOrderAndTheirSentMark(): void
    {
        $sql = (string) file_get_contents(dirname(__DIR__, 3).'/migrations/0001_create_runs_and_outbox.sql');

        self::assertStringContainsString('sequence    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY', $sql);
        self::assertStringContainsString('sent_at     timestamptz', $sql);
    }
}
