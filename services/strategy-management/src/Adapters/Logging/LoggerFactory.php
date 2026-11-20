<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Logging;

use Monolog\Handler\StreamHandler;
use Monolog\Level;
use Monolog\Logger;
use Psr\Log\LoggerInterface;
use StrategyManagement\Adapters\Config\ConfigurationError;
use StrategyManagement\Adapters\Config\Environment;

/** Builds the process logger: JSON lines on standard output , level from `LOG_LEVEL`. */
final class LoggerFactory
{
    private const STANDARD_OUTPUT = 'php://stdout';

    public static function create(Environment $environment, CorrelationContext $context): LoggerInterface
    {
        return self::build($environment, $context, self::level(strtolower($environment->optional('LOG_LEVEL', 'info'))));
    }

    /**
     * The logger of the framework's own components: warnings and worse only, because their routine messages
     * (for example one line per matched route, health checks included) do not belong above debug.
     */
    public static function createForFramework(Environment $environment, CorrelationContext $context): LoggerInterface
    {
        $configured = self::level(strtolower($environment->optional('LOG_LEVEL', 'info')));

        return self::build($environment, $context, $configured->isHigherThan(Level::Warning) ? $configured : Level::Warning);
    }

    private static function build(Environment $environment, CorrelationContext $context, Level $level): LoggerInterface
    {
        $service = $environment->optional('SERVICE_NAME', 'strategy-management');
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
