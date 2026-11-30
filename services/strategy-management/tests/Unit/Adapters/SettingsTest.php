<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Adapters;

use PHPUnit\Framework\TestCase;
use StrategyManagement\Adapters\Amqp\AmqpSettings;
use StrategyManagement\Adapters\Config\ConfigurationError;
use StrategyManagement\Adapters\Config\Environment;
use StrategyManagement\Adapters\Config\RunSettings;
use StrategyManagement\Adapters\Kafka\KafkaSettings;
use StrategyManagement\Adapters\Persistence\DatabaseSettings;
use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\Timeframe;

final class SettingsTest extends TestCase
{
    private string $secretFile;

    protected function setUp(): void
    {
        $this->secretFile = tempnam(sys_get_temp_dir(), 'management-secret-') ?: '';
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
            'DATABASE_NAME' => 'strategy_management',
            'DATABASE_USER' => 'strategy_management',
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

    public function testKafkaProducerWaitsForAllReplicasAndIsIdempotent(): void
    {
        $settings = KafkaSettings::fromEnvironment(new Environment([
            'KAFKA_BOOTSTRAP' => 'kafka:9092',
            'KAFKA_USERNAME' => 'strategy-management',
            'KAFKA_PASSWORD_FILE' => $this->secretFile,
        ]));

        $properties = $settings->toProperties();

        self::assertSame('strategy.runs.v1', $settings->topic());
        self::assertSame('all', $properties['acks']);
        self::assertSame('true', $properties['enable.idempotence']);
        self::assertSame('none', $properties['compression.codec']);
        self::assertSame('SASL_PLAINTEXT', $properties['security.protocol']);
        self::assertSame('SCRAM-SHA-512', $properties['sasl.mechanisms']);
        self::assertSame('strategy-management', $properties['sasl.username']);
        self::assertSame('throwaway', $properties['sasl.password']);
    }

    public function testKafkaSettingsWithoutAUserConfigureNoAuthentication(): void
    {
        $properties = KafkaSettings::fromEnvironment(new Environment(['KAFKA_BOOTSTRAP' => 'kafka:9092']))->toProperties();

        self::assertArrayNotHasKey('security.protocol', $properties);
        self::assertSame('all', $properties['acks']);
    }

    public function testKafkaUserWithoutPasswordFileFailsFast(): void
    {
        $this->expectException(ConfigurationError::class);

        KafkaSettings::fromEnvironment(new Environment(['KAFKA_BOOTSTRAP' => 'kafka:9092', 'KAFKA_USERNAME' => 'strategy-management']));
    }

    public function testKafkaPasswordFileWithoutUserFailsFast(): void
    {
        $this->expectException(ConfigurationError::class);

        KafkaSettings::fromEnvironment(new Environment(['KAFKA_BOOTSTRAP' => 'kafka:9092', 'KAFKA_PASSWORD_FILE' => $this->secretFile]));
    }

    public function testAmqpSettingsUseTheTraderVirtualHostAndTheContractNames(): void
    {
        $settings = AmqpSettings::fromEnvironment(new Environment([
            'RABBITMQ_URL_HOST' => 'rabbitmq',
            'RABBITMQ_USERNAME' => 'strategy-management',
            'RABBITMQ_PASSWORD_FILE' => $this->secretFile,
        ]));

        $options = $settings->toConnectionOptions();

        self::assertSame('rabbitmq', $options['host']);
        self::assertSame(5672, $options['port']);
        self::assertSame('trader', $options['vhost']);
        self::assertSame('strategy-management', $options['login']);
        self::assertSame('throwaway', $options['password']);
        self::assertSame('run.commands', $settings->commandsExchange());
        self::assertSame('strategy-management.status', $settings->statusQueue());
    }

    public function testAmqpSettingsRequireHostAndAccount(): void
    {
        $this->expectException(ConfigurationError::class);

        AmqpSettings::fromEnvironment(new Environment(['RABBITMQ_USERNAME' => 'strategy-management', 'RABBITMQ_PASSWORD_FILE' => $this->secretFile]));
    }

    public function testAmqpSettingsRejectAMalformedPort(): void
    {
        $this->expectException(ConfigurationError::class);

        AmqpSettings::fromEnvironment(new Environment([
            'RABBITMQ_URL_HOST' => 'rabbitmq',
            'RABBITMQ_PORT' => 'amqp',
            'RABBITMQ_USERNAME' => 'u',
            'RABBITMQ_PASSWORD_FILE' => $this->secretFile,
        ]));
    }

    public function testRunDefaultsFollowTheDocumentedDefaults(): void
    {
        $defaults = RunSettings::defaults(new Environment([]));

        self::assertSame('every-fifth-candle', $defaults->strategyId()->toString());
        self::assertSame(Timeframe::M5, $defaults->timeframe());
        self::assertTrue($defaults->serves(Instrument::fromString('EURUSD')));
        self::assertFalse($defaults->serves(Instrument::fromString('GBPUSD')));
        self::assertSame(60, RunSettings::startTimeout(new Environment([]))->seconds());
    }

    public function testRunDefaultsAreConfigurable(): void
    {
        $environment = new Environment([
            'DEFAULT_STRATEGY_ID' => 'other-strategy',
            'DEFAULT_STRATEGY_TIMEFRAME' => 'M15',
            'SERVED_INSTRUMENTS' => 'EURUSD, GBPUSD',
            'RUN_START_TIMEOUT_SECONDS' => '5',
        ]);

        $defaults = RunSettings::defaults($environment);

        self::assertSame('other-strategy', $defaults->strategyId()->toString());
        self::assertSame(Timeframe::M15, $defaults->timeframe());
        self::assertTrue($defaults->serves(Instrument::fromString('GBPUSD')));
        self::assertSame(5, RunSettings::startTimeout($environment)->seconds());
    }

    public function testTheDefaultTimeframeAcceptsM3AndH1(): void
    {
        self::assertSame(Timeframe::M3, RunSettings::defaults(new Environment(['DEFAULT_STRATEGY_TIMEFRAME' => 'M3']))->timeframe());
        self::assertSame(Timeframe::H1, RunSettings::defaults(new Environment(['DEFAULT_STRATEGY_TIMEFRAME' => 'H1']))->timeframe());
    }

    public function testAnUnknownDefaultTimeframeFailsWithTheAllowedValues(): void
    {
        $this->expectException(ConfigurationError::class);
        $this->expectExceptionMessage('DEFAULT_STRATEGY_TIMEFRAME must be one of M1, M3, M5, M15, H1');

        RunSettings::defaults(new Environment(['DEFAULT_STRATEGY_TIMEFRAME' => 'M2']));
    }

    public function testKnownStrategiesDefaultToTheFiveDemoStrategies(): void
    {
        $known = RunSettings::knownStrategies(new Environment([]));

        self::assertSame('every-fifth-candle, demo-buy, demo-sell, demo-message, demo-h1-direction', $known->describe());
    }

    public function testKnownStrategiesAreConfigurable(): void
    {
        $known = RunSettings::knownStrategies(new Environment(['KNOWN_STRATEGY_IDS' => 'demo-buy, demo-sell']));

        self::assertSame('demo-buy, demo-sell', $known->describe());
    }

    public function testMalformedKnownStrategiesFailFast(): void
    {
        $this->expectException(ConfigurationError::class);

        RunSettings::knownStrategies(new Environment(['KNOWN_STRATEGY_IDS' => 'demo-buy,Bad Id']));
    }

    public function testInvalidRunConfigurationFailsFast(): void
    {
        foreach ([
            ['DEFAULT_STRATEGY_TIMEFRAME' => 'H4'],
            ['SERVED_INSTRUMENTS' => 'eurusd'],
            ['DEFAULT_STRATEGY_ID' => 'Bad Id'],
        ] as $variables) {
            try {
                RunSettings::defaults(new Environment($variables));
                self::fail('expected ConfigurationError for '.json_encode($variables));
            } catch (ConfigurationError) {
                $this->addToAssertionCount(1);
            }
        }
        foreach (['0', '-5', 'soon', '1.5'] as $timeout) {
            try {
                RunSettings::startTimeout(new Environment(['RUN_START_TIMEOUT_SECONDS' => $timeout]));
                self::fail('expected ConfigurationError for timeout '.$timeout);
            } catch (ConfigurationError) {
                $this->addToAssertionCount(1);
            }
        }
    }
}
