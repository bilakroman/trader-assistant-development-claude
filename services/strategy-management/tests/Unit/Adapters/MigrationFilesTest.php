<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Adapters;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Adapters\Persistence\MigrationFiles;

final class MigrationFilesTest extends TestCase
{
    private string $directory;

    protected function setUp(): void
    {
        $this->directory = sys_get_temp_dir().'/management-migrations-'.bin2hex(random_bytes(4));
        mkdir($this->directory);
    }

    protected function tearDown(): void
    {
        array_map('unlink', glob($this->directory.'/*') ?: []);
        rmdir($this->directory);
    }

    public function testVersionsComeInFileNameOrder(): void
    {
        file_put_contents($this->directory.'/0002_add_index.sql', 'SELECT 2;');
        file_put_contents($this->directory.'/0001_create_table.sql', 'SELECT 1;');
        file_put_contents($this->directory.'/notes.txt', 'ignored');

        self::assertSame(['0001_create_table', '0002_add_index'], (new MigrationFiles($this->directory))->versions());
    }

    public function testContentOfAVersionIsItsFile(): void
    {
        file_put_contents($this->directory.'/0001_create_table.sql', 'SELECT 1;');

        self::assertSame('SELECT 1;', (new MigrationFiles($this->directory))->contentOf('0001_create_table'));
    }

    public function testTheMigrationsOfTheServiceAreVersionedFromOne(): void
    {
        $versions = (new MigrationFiles(dirname(__DIR__, 3).'/migrations'))->versions();

        self::assertSame('0001_create_runs_and_outbox', $versions[0]);
    }
}
