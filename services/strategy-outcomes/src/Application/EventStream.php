<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

/** The stream of strategy event messages, consumed in a consumer group with manual offset commits. */
interface EventStream
{
    /**
     * The next message, or null when none arrived within the timeout.
     *
     * @param positive-int $timeoutMs
     *
     * @throws StreamFailure when the stream cannot continue
     */
    public function next(int $timeoutMs): ?StreamMessage;

    /**
     * Records that the message and everything before it is processed.
     *
     * @throws StreamFailure when the commit is refused; the message may then be delivered again
     */
    public function commit(StreamMessage $message): void;

    /** Whether the consumer is assigned its partitions and the broker answers. */
    public function isConnected(): bool;

    /** Messages published but not yet committed by this consumer group; null when unknown. */
    public function lag(): ?int;

    /** Leaves the consumer group cleanly. */
    public function close(): void;
}
