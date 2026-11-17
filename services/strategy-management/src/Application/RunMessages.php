<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunSnapshot;
use StrategyManagement\Domain\RunStateChanged;

/** Builds the outgoing messages exactly as run-command.schema.json and run-message.schema.json define them. */
final readonly class RunMessages
{
    public const EXECUTOR_ROUTING_KEY = 'strategy-execution';
    private const PRODUCER = 'strategy-management';
    private const SCHEMA_VERSION = 1;
    private const TIME_FORMAT = 'Y-m-d\TH:i:s.v\Z';
    private const JSON_OPTIONS = JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES;

    public function __construct(private Clock $clock, private IdGenerator $ids)
    {
    }

    public function startCommand(RunSnapshot $run): OutgoingMessage
    {
        $commandId = $this->ids->newId();

        return new OutgoingMessage(OutgoingDestination::ExecutorCommands, self::EXECUTOR_ROUTING_KEY, $commandId, json_encode([
            'command_id' => $commandId,
            'type' => 'run.start',
            'schema_version' => self::SCHEMA_VERSION,
            'issued_at' => $this->now(),
            'producer' => self::PRODUCER,
            'run_id' => $run->runId->toString(),
            'strategy_id' => $run->strategyId->toString(),
            'instrument' => $run->instrument->toString(),
            'timeframe' => $run->timeframe->value,
            'mode' => $run->mode->value,
        ], self::JSON_OPTIONS));
    }

    public function stopCommand(RunId $runId): OutgoingMessage
    {
        $commandId = $this->ids->newId();

        return new OutgoingMessage(OutgoingDestination::ExecutorCommands, self::EXECUTOR_ROUTING_KEY, $commandId, json_encode([
            'command_id' => $commandId,
            'type' => 'run.stop',
            'schema_version' => self::SCHEMA_VERSION,
            'issued_at' => $this->now(),
            'producer' => self::PRODUCER,
            'run_id' => $runId->toString(),
        ], self::JSON_OPTIONS));
    }

    public function stateChanged(RunStateChanged $change): OutgoingMessage
    {
        $run = $change->run;
        $messageId = $run->runId->deriveUuid((string) $run->stateVersion->toInt());

        return new OutgoingMessage(OutgoingDestination::RunStates, $run->runId->toString(), $messageId, json_encode([
            'message_id' => $messageId,
            'type' => 'run.state_changed',
            'schema_version' => self::SCHEMA_VERSION,
            'produced_at' => $this->now(),
            'producer' => self::PRODUCER,
            'payload' => RunRepresentation::of($run),
        ], self::JSON_OPTIONS));
    }

    private function now(): string
    {
        return $this->clock->now()->format(self::TIME_FORMAT);
    }
}
