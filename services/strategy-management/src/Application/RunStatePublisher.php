<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

/** Publishes a run state message to the run stream and returns only after all replicas acknowledged it. */
interface RunStatePublisher
{
    /** @throws PublishFailed */
    public function publish(OutgoingMessage $message): void;
}
