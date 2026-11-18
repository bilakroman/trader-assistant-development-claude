<?php

declare(strict_types=1);

namespace StrategyManagement\Domain;

use DateTimeImmutable;

/**
 * A run of one strategy on one instrument and timeframe. Each method is one row of the transition table of
 * commands.md; a change the table does not allow raises IllegalRunTransition and leaves the run untouched.
 */
final class Run
{
    /** @var list<RunStateChanged> */
    private array $events = [];

    private function __construct(
        private readonly RunId $id,
        private readonly StrategyId $strategyId,
        private readonly Instrument $instrument,
        private readonly Timeframe $timeframe,
        private readonly RunMode $mode,
        private RunState $state,
        private ?StateReason $reason,
        private StateVersion $version,
        private readonly DateTimeImmutable $createdAt,
        private ?DateTimeImmutable $startedAt,
        private ?DateTimeImmutable $stoppedAt,
        private DateTimeImmutable $updatedAt,
    ) {
    }

    /** Row "Start request": (none) -> starting. */
    public static function requestStart(
        RunId $id,
        StrategyId $strategyId,
        Instrument $instrument,
        Timeframe $timeframe,
        RunMode $mode,
        DateTimeImmutable $at,
    ): self {
        $run = new self($id, $strategyId, $instrument, $timeframe, $mode, RunState::Starting, null, StateVersion::first(), $at, null, null, $at);
        $run->record(null);

        return $run;
    }

    /** Rebuilds a stored run; records no event. */
    public static function restore(RunSnapshot $snapshot): self
    {
        return new self(
            $snapshot->runId,
            $snapshot->strategyId,
            $snapshot->instrument,
            $snapshot->timeframe,
            $snapshot->mode,
            $snapshot->state,
            $snapshot->stateReason,
            $snapshot->stateVersion,
            $snapshot->createdAt,
            $snapshot->startedAt,
            $snapshot->stoppedAt,
            $snapshot->updatedAt,
        );
    }

    /** Row "run.status running": starting -> running. */
    public function confirmRunning(DateTimeImmutable $at): void
    {
        $this->requireOneOf('run.status running', [RunState::Starting]);
        $this->startedAt = $at;
        $this->change(RunState::Running, null, $at);
    }

    /** Row "Stop request": starting, running -> stopping. */
    public function requestStop(DateTimeImmutable $at): void
    {
        $this->requireOneOf('a stop request', [RunState::Starting, RunState::Running]);
        $this->change(RunState::Stopping, null, $at);
    }

    /** Row "run.status stopped": stopping, running, starting -> stopped, with the reason of the status. */
    public function markStopped(?StateReason $reason, DateTimeImmutable $at): void
    {
        $this->requireOneOf('run.status stopped', [RunState::Stopping, RunState::Running, RunState::Starting]);
        $this->stoppedAt = $at;
        $this->change(RunState::Stopped, $reason, $at);
    }

    /** Row "run.status failed": any active state -> failed, with the reason of the status. */
    public function markFailed(?StateReason $reason, DateTimeImmutable $at): void
    {
        $this->requireActive('run.status failed');
        $this->stoppedAt = $at;
        $this->change(RunState::Failed, $reason, $at);
    }

    /** Row "No running within the start timeout": starting -> failed, reason start_timeout. */
    public function expireStart(DateTimeImmutable $at): void
    {
        $this->requireOneOf('the start timeout', [RunState::Starting]);
        $this->stoppedAt = $at;
        $this->change(RunState::Failed, StateReason::StartTimeout, $at);
    }

    /** Row "executor.started": any active state -> stopped, reason executor_restarted. */
    public function executorRestarted(DateTimeImmutable $at): void
    {
        $this->requireActive('executor.started');
        $this->stoppedAt = $at;
        $this->change(RunState::Stopped, StateReason::ExecutorRestarted, $at);
    }

    public function id(): RunId
    {
        return $this->id;
    }

    public function state(): RunState
    {
        return $this->state;
    }

    public function createdAt(): DateTimeImmutable
    {
        return $this->createdAt;
    }

    public function snapshot(): RunSnapshot
    {
        return new RunSnapshot(
            $this->id,
            $this->strategyId,
            $this->instrument,
            $this->timeframe,
            $this->mode,
            $this->state,
            $this->reason,
            $this->version,
            $this->createdAt,
            $this->startedAt,
            $this->stoppedAt,
            $this->updatedAt,
        );
    }

    /**
     * The state changes recorded since the last call; the caller owns them afterwards.
     *
     * @return list<RunStateChanged>
     */
    public function pullEvents(): array
    {
        $events = $this->events;
        $this->events = [];

        return $events;
    }

    private function change(RunState $to, ?StateReason $reason, DateTimeImmutable $at): void
    {
        $previous = $this->state;
        $this->state = $to;
        $this->reason = $reason;
        $this->version = $this->version->next();
        $this->updatedAt = $at;
        $this->record($previous);
    }

    private function record(?RunState $previous): void
    {
        $this->events[] = new RunStateChanged($this->snapshot(), $previous);
    }

    /** @param list<RunState> $allowed */
    private function requireOneOf(string $event, array $allowed): void
    {
        if (!in_array($this->state, $allowed, true)) {
            throw IllegalRunTransition::of($event, $this->state);
        }
    }

    private function requireActive(string $event): void
    {
        if (!$this->state->isActive()) {
            throw IllegalRunTransition::of($event, $this->state);
        }
    }
}
