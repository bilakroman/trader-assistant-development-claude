<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Config;

use StrategyManagement\Application\KnownStrategies;
use StrategyManagement\Application\RunDefaults;
use StrategyManagement\Application\StartTimeout;
use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\InvalidRunValue;
use StrategyManagement\Domain\StrategyId;
use StrategyManagement\Domain\Timeframe;

/** Run configuration: the default strategy, its timeframe, the served instruments and the start timeout. */
final class RunSettings
{
    private const DEFAULT_STRATEGY = 'every-fifth-candle';
    private const DEFAULT_KNOWN_STRATEGIES = 'every-fifth-candle,demo-buy,demo-sell,demo-message,demo-h1-direction';
    private const DEFAULT_TIMEFRAME = 'M5';
    private const DEFAULT_INSTRUMENTS = 'EURUSD';
    private const DEFAULT_TIMEOUT_SECONDS = '60';

    public static function defaults(Environment $environment): RunDefaults
    {
        try {
            $instruments = array_map(
                static fn (string $code): Instrument => Instrument::fromString(trim($code)),
                explode(',', $environment->optional('SERVED_INSTRUMENTS', self::DEFAULT_INSTRUMENTS)),
            );

            return new RunDefaults(
                StrategyId::fromString($environment->optional('DEFAULT_STRATEGY_ID', self::DEFAULT_STRATEGY)),
                Timeframe::tryFrom($environment->optional('DEFAULT_STRATEGY_TIMEFRAME', self::DEFAULT_TIMEFRAME))
                    ?? throw ConfigurationError::because('DEFAULT_STRATEGY_TIMEFRAME must be one of '.Timeframe::describeAll()),
                $instruments,
            );
        } catch (InvalidRunValue $error) {
            throw ConfigurationError::because($error->getMessage());
        }
    }

    public static function knownStrategies(Environment $environment): KnownStrategies
    {
        try {
            return new KnownStrategies(array_map(
                static fn (string $id): StrategyId => StrategyId::fromString(trim($id)),
                explode(',', $environment->optional('KNOWN_STRATEGY_IDS', self::DEFAULT_KNOWN_STRATEGIES)),
            ));
        } catch (InvalidRunValue $error) {
            throw ConfigurationError::because($error->getMessage());
        }
    }

    public static function startTimeout(Environment $environment): StartTimeout
    {
        $value = $environment->optional('RUN_START_TIMEOUT_SECONDS', self::DEFAULT_TIMEOUT_SECONDS);
        if (1 !== preg_match('/^[1-9]\d{0,5}$/D', $value)) {
            throw ConfigurationError::because('RUN_START_TIMEOUT_SECONDS must be a positive number of seconds');
        }

        return new StartTimeout((int) $value);
    }
}
