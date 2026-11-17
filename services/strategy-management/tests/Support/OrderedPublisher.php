<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use StrategyManagement\Application\CommandPublisher;
use StrategyManagement\Application\OutgoingMessage;
use StrategyManagement\Application\RunStatePublisher;

/** Test double of a publisher port that appends its label to a log shared with another publisher. */
final readonly class OrderedPublisher implements CommandPublisher, RunStatePublisher
{
    public function __construct(private string $label, private PublishLog $log)
    {
    }

    public function publish(OutgoingMessage $message): void
    {
        $this->log->add($this->label);
    }
}
