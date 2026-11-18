<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use StrategyManagement\Application\CommandPublisher;
use StrategyManagement\Application\OutgoingMessage;
use StrategyManagement\Application\PublishFailed;
use StrategyManagement\Application\RunStatePublisher;

/** Test double of both publisher ports: records what the broker confirmed and can refuse to confirm. */
final class RecordingPublisher implements CommandPublisher, RunStatePublisher
{
    /** @var list<string> message ids in confirmation order */
    public array $confirmed = [];
    public bool $refuse = false;

    public function publish(OutgoingMessage $message): void
    {
        if ($this->refuse) {
            throw PublishFailed::because('the test broker does not confirm');
        }
        $this->confirmed[] = $message->messageId();
    }
}
