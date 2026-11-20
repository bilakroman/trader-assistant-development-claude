<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use Psr\Log\LoggerInterface;

/** Ready when the configured default strategy is one the stack knows; an unknown id is logged once. */
final class ConfiguredStrategyReadiness implements ReadinessCheck
{
    private bool $rejectionLogged = false;

    public function __construct(
        private readonly RunDefaults $defaults,
        private readonly KnownStrategies $known,
        private readonly LoggerInterface $logger,
    ) {
    }

    public function name(): string
    {
        return 'strategy';
    }

    public function isReady(): bool
    {
        if ($this->known->includes($this->defaults->strategyId())) {
            return true;
        }
        if (!$this->rejectionLogged) {
            $this->rejectionLogged = true;
            $this->logger->error('DEFAULT_STRATEGY_ID is not a known strategy; the service stays not ready', [
                'strategy_id' => $this->defaults->strategyId()->toString(),
                'known_strategy_ids' => $this->known->describe(),
            ]);
        }

        return false;
    }
}
