<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Metrics;

use Prometheus\CollectorRegistry;
use Prometheus\Storage\APC;
use Prometheus\Storage\InMemory;
use StrategyManagement\Adapters\Config\ConfigurationError;
use StrategyManagement\Adapters\Config\Environment;

/**
 * The HTTP container handles each request in a fresh state, so its metrics live in shared memory (APCu);
 * the worker is one process and keeps them in memory. `METRICS_STORAGE` selects: `apcu` or `memory`.
 */
final class MetricsRegistryFactory
{
    public static function create(Environment $environment): CollectorRegistry
    {
        $storage = match ($environment->optional('METRICS_STORAGE', 'memory')) {
            'apcu' => new APC(),
            'memory' => new InMemory(),
            default => throw ConfigurationError::because('METRICS_STORAGE must be apcu or memory'),
        };

        return new CollectorRegistry($storage, false);
    }
}
