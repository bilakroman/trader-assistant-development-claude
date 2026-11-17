<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Adapters;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Adapters\Config\ConfigurationError;
use StrategyManagement\Adapters\Config\Environment;

final class EnvironmentTest extends TestCase
{
    private string $directory;

    protected function setUp(): void
    {
        $this->directory = sys_get_temp_dir().'/management-env-'.bin2hex(random_bytes(4));
        mkdir($this->directory);
    }

    protected function tearDown(): void
    {
        array_map('unlink', glob($this->directory.'/*') ?: []);
        rmdir($this->directory);
    }

    public function testRequiredVariableIsReturned(): void
    {
        self::assertSame('db', (new Environment(['DATABASE_HOST' => 'db']))->required('DATABASE_HOST'));
    }

    public function testMissingRequiredVariableFailsFast(): void
    {
        $this->expectException(ConfigurationError::class);

        (new Environment([]))->required('DATABASE_HOST');
    }

    public function testEmptyRequiredVariableFailsFast(): void
    {
        $this->expectException(ConfigurationError::class);

        (new Environment(['DATABASE_HOST' => '']))->required('DATABASE_HOST');
    }

    public function testOptionalVariableFallsBackToItsDefault(): void
    {
        self::assertSame('info', (new Environment([]))->optional('LOG_LEVEL', 'info'));
        self::assertSame('debug', (new Environment(['LOG_LEVEL' => 'debug']))->optional('LOG_LEVEL', 'info'));
    }

    public function testSecretIsReadFromTheFileTheVariableNames(): void
    {
        file_put_contents($this->directory.'/pw', "throwaway-secret\n");
        $environment = new Environment(['DATABASE_PASSWORD_FILE' => $this->directory.'/pw']);

        self::assertSame('throwaway-secret', $environment->secret('DATABASE_PASSWORD'));
    }

    public function testMissingSecretFileFailsFastWithoutNamingItsContent(): void
    {
        $environment = new Environment(['DATABASE_PASSWORD_FILE' => $this->directory.'/absent']);

        $this->expectException(ConfigurationError::class);

        $environment->secret('DATABASE_PASSWORD');
    }

    public function testEmptySecretFileFailsFast(): void
    {
        file_put_contents($this->directory.'/pw', "\n");
        $environment = new Environment(['DATABASE_PASSWORD_FILE' => $this->directory.'/pw']);

        $this->expectException(ConfigurationError::class);

        $environment->secret('DATABASE_PASSWORD');
    }
}
