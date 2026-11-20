<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints;

use StrategyManagement\Adapters\Metrics\PrometheusMetrics;
use StrategyManagement\Application\ReadinessCheck;
use StrategyManagement\Application\ReadinessReport;

/** `/health/live`, `/health/ready` and `/metrics`, shared by the HTTP container and the worker's own server. */
final readonly class OperationalEndpoints
{
    public const LIVE = '/health/live';
    public const READY = '/health/ready';
    public const METRICS = '/metrics';
    private const JSON = 'application/json';

    /** @param list<ReadinessCheck> $checks */
    public function __construct(private array $checks, private PrometheusMetrics $metrics)
    {
    }

    /** The response for a path, or null when the path is not an operational endpoint. */
    public function respond(string $path): ?EndpointResponse
    {
        return match ($path) {
            self::LIVE => new EndpointResponse(200, self::JSON, '{"status":"ok"}'),
            self::READY => $this->ready(),
            self::METRICS => new EndpointResponse(200, PrometheusMetrics::CONTENT_TYPE, $this->metrics->render()),
            default => null,
        };
    }

    private function ready(): EndpointResponse
    {
        $report = ReadinessReport::of($this->checks);

        return new EndpointResponse($report->isReady() ? 200 : 503, self::JSON, json_encode($report->toBody(), JSON_THROW_ON_ERROR));
    }
}
