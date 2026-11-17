<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Metrics;

use Prometheus\CollectorRegistry;

/** The default metrics of the PHP runtime and the process, refreshed at every scrape. */
final readonly class RuntimeMetrics
{
    private const STATUS_FILE = '/proc/self/status';

    public function publishTo(CollectorRegistry $registry): void
    {
        $registry->getOrRegisterGauge('', 'php_memory_usage_bytes', 'Memory allocated by the PHP engine.')->set(memory_get_usage(true));
        $registry->getOrRegisterGauge('', 'php_memory_peak_usage_bytes', 'Peak memory allocated by the PHP engine.')->set(memory_get_peak_usage(true));
        $registry->getOrRegisterGauge('', 'php_info', 'PHP version.', ['version'])->set(1, [PHP_VERSION]);
        $resident = $this->residentMemoryBytes();
        if (null !== $resident) {
            $registry->getOrRegisterGauge('', 'process_resident_memory_bytes', 'Resident memory of the process.')->set($resident);
        }
        $usage = getrusage();
        if (false !== $usage) {
            $cpu = $usage['ru_utime.tv_sec'] + $usage['ru_stime.tv_sec'] + ($usage['ru_utime.tv_usec'] + $usage['ru_stime.tv_usec']) / 1_000_000;
            $registry->getOrRegisterGauge('', 'process_cpu_seconds', 'User and system CPU time of the process.')->set($cpu);
        }
    }

    private function residentMemoryBytes(): ?int
    {
        $status = is_readable(self::STATUS_FILE) ? file_get_contents(self::STATUS_FILE) : false;
        if (false === $status || 1 !== preg_match('/^VmRSS:\s+(\d+)\s+kB/m', $status, $matches)) {
            return null;
        }

        return (int) $matches[1] * 1024;
    }
}
