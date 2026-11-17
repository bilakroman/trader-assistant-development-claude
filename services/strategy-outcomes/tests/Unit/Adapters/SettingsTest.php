<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit\Adapters;

use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Adapters\Config\ConfigurationError;
use StrategyOutcomes\Adapters\Config\Environment;
use StrategyOutcomes\Adapters\Kafka\KafkaSettings;
use StrategyOutcomes\Adapters\Persistence\DatabaseSettings;

final class SettingsTest extends TestCase
{
    private string $secretFile;

    protected function setUp(): void
    {
        $this->secretFile = tempnam(sys_get_temp_dir(), 'outcomes-secret-') ?: '';
        file_put_contents($this->secretFile, "throwaway\n");
    }

    protected function tearDown(): void
    {
        unlink($this->secretFile);
    }

    public function testDatabaseSettingsBecomeConnectionParameters(): void
    {
        $settings = DatabaseSettings::fromEnvironment(new Environment([
            'DATABASE_HOST' => 'postgres',
            'DATABASE_NAME' => 'strategy_outcomes',
            'DATABASE_USER' => 'strategy_outcomes',
            'DATABASE_PASSWORD_FILE' => $this->secretFile,
        ]));

        $parameters = $settings->toConnectionParameters();

        self::assertSame('pdo_pgsql', $parameters['driver']);
        self::assertSame('postgres', $parameters['host']);
        self::assertSame(5432, $parameters['port']);
        self::assertSame('throwaway', $parameters['password']);
    }

    public function testDatabaseSettingsRejectAMalformedPort(): void
    {
        $this->expectException(ConfigurationError::class);

        DatabaseSettings::fromEnvironment(new Environment([
            'DATABASE_HOST' => 'postgres',
            'DATABASE_PORT' => 'five',
            'DATABASE_NAME' => 'n',
            'DATABASE_USER' => 'u',
            'DATABASE_PASSWORD_FILE' => $this->secretFile,
        ]));
    }

    public function testKafkaSettingsUseScramWhenAUserIsConfigured(): void
    {
        $settings = KafkaSettings::fromEnvironment(new Environment([
            'KAFKA_BOOTSTRAP' => 'kafka:9092',
            'KAFKA_USERNAME' => 'strategy-outcomes',
            'KAFKA_PASSWORD_FILE' => $this->secretFile,
        ]));

        $properties = $settings->toProperties();

        self::assertSame('strategy.events.v1', $settings->topic());
        self::assertSame('strategy-outcomes', $properties['group.id']);
        self::assertSame('false', $properties['enable.auto.commit']);
        self::assertSame('earliest', $properties['auto.offset.reset']);
        self::assertSame('SASL_PLAINTEXT', $properties['security.protocol']);
        self::assertSame('SCRAM-SHA-512', $properties['sasl.mechanisms']);
        self::assertSame('throwaway', $properties['sasl.password']);
    }

    public function testKafkaSettingsWithoutAUserConfigureNoAuthentication(): void
    {
        $properties = KafkaSettings::fromEnvironment(new Environment(['KAFKA_BOOTSTRAP' => 'kafka:9092']))->toProperties();

        self::assertArrayNotHasKey('security.protocol', $properties);
    }

    public function testKafkaUserWithoutPasswordFileFailsFast(): void
    {
        $this->expectException(ConfigurationError::class);

        KafkaSettings::fromEnvironment(new Environment(['KAFKA_BOOTSTRAP' => 'kafka:9092', 'KAFKA_USERNAME' => 'strategy-outcomes']));
    }

    public function testKafkaPasswordFileWithoutUserFailsFast(): void
    {
        $this->expectException(ConfigurationError::class);

        KafkaSettings::fromEnvironment(new Environment(['KAFKA_BOOTSTRAP' => 'kafka:9092', 'KAFKA_PASSWORD_FILE' => $this->secretFile]));
    }
}
