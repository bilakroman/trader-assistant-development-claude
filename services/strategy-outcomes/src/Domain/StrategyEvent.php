<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

/** An event produced by a strategy run. Immutable once stored; belongs to exactly one run. */
final readonly class StrategyEvent
{
    public function __construct(
        private EventId $eventId,
        private RunId $runId,
        private StrategyId $strategyId,
        private Sequence $sequence,
        private EventTime $eventTime,
        private EventType $type,
        private EventText $text,
        private ?EventDetails $details,
    ) {
    }

    public function eventId(): EventId
    {
        return $this->eventId;
    }

    public function runId(): RunId
    {
        return $this->runId;
    }

    public function strategyId(): StrategyId
    {
        return $this->strategyId;
    }

    public function sequence(): Sequence
    {
        return $this->sequence;
    }

    public function eventTime(): EventTime
    {
        return $this->eventTime;
    }

    public function type(): EventType
    {
        return $this->type;
    }

    public function text(): EventText
    {
        return $this->text;
    }

    public function details(): ?EventDetails
    {
        return $this->details;
    }
}
