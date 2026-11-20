<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** The outcome of all readiness checks of a container. */
final readonly class ReadinessReport
{
    /** @param array<string, bool> $checks readiness per check name */
    private function __construct(private array $checks)
    {
    }

    /** @param iterable<ReadinessCheck> $checks */
    public static function of(iterable $checks): self
    {
        $results = [];
        foreach ($checks as $check) {
            $results[$check->name()] = $check->isReady();
        }

        return new self($results);
    }

    public function isReady(): bool
    {
        return !in_array(false, $this->checks, true);
    }

    /** @return array{status: string, checks: array<string, string>} the body of the health endpoints */
    public function toBody(): array
    {
        return [
            'status' => $this->isReady() ? 'ok' : 'unavailable',
            'checks' => array_map(static fn (bool $ready): string => $ready ? 'ok' : 'unavailable', $this->checks),
        ];
    }
}
