<?php

declare(strict_types=1);

namespace StrategyOutcomes\Adapters\Logging;

use Monolog\Handler\StreamHandler;
use Monolog\Level;
use Monolog\Logger;
use Psr\Log\LoggerInterface;
use StrategyOutcomes\Adapters\Config\ConfigurationError;
use StrategyOutcomes\Adapters\Config\Environment;

/** Builds the process logger: JSON lines on standard output (file descriptor 1), level from `LOG_LEVEL`. */
final class LoggerFactory
{
    private const STANDARD_OUTPUT = 'php://fd/1';

    public static function create(Environment $environment, CorrelationContext $context): LoggerInterface
    {
        $service = $environment->optional('SERVICE_NAME', 'strategy-outcomes');
        $level = self::level(strtolower($environment->optional('LOG_LEVEL', 'info')));
        $handler = new StreamHandler(self::STANDARD_OUTPUT, $level);
        $handler->setFormatter(new JsonLineFormatter($service));

        return new Logger($service, [$handler], [new CorrelationProcessor($context)]);
    }

    private static function level(string $name): Level
    {
        foreach (Level::cases() as $level) {
            if (strtolower($level->getName()) === $name) {
                return $level;
            }
        }

        throw ConfigurationError::because('LOG_LEVEL is not a known log level');
    }
}
