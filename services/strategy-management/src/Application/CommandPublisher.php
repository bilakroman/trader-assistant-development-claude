<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** Publishes a command to the executor and returns only after the broker confirmed it. */
interface CommandPublisher
{
    /** @throws PublishFailed|MessagingUnavailable */
    public function publish(OutgoingMessage $message): void;
}
