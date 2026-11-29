<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use DateTimeImmutable;
use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\OutgoingDestination;
use StrategyManagement\Application\RunMessages;
use StrategyManagement\Application\RunRepresentation;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\RunState;
use StrategyManagement\Domain\RunStateChanged;
use StrategyManagement\Domain\StateReason;
use StrategyManagement\Domain\Timeframe;
use StrategyManagement\Tests\Support\ContractSchemas;
use StrategyManagement\Tests\Support\FixedClock;
use StrategyManagement\Tests\Support\RunFactory;
use StrategyManagement\Tests\Support\SequentialIds;

/** Every message the service builds must validate against its contract schema. */
final class RunMessagesTest extends TestCase
{
    private RunMessages $messages;

    protected function setUp(): void
    {
        $this->messages = new RunMessages(new FixedClock(), new SequentialIds());
    }

    public function testTheStartCommandFollowsTheSchemaAndTheExample(): void
    {
        $message = $this->messages->startCommand(RunFactory::starting()->snapshot());

        $body = json_decode($message->body(), false, 512, JSON_THROW_ON_ERROR);
        self::assertSame([], (new ContractSchemas())->errorsAgainstSchemaFile('run-command.schema.json', $body));
        self::assertSame('run.start', $body->type);
        self::assertSame(RunFactory::RUN_ID, $body->run_id);
        self::assertSame('every-fifth-candle', $body->strategy_id);
        self::assertSame('EURUSD', $body->instrument);
        self::assertSame('M5', $body->timeframe);
        self::assertSame('live', $body->mode);
        self::assertSame($body->command_id, $message->messageId());
        self::assertSame(OutgoingDestination::ExecutorCommands, $message->destination());
        self::assertSame('strategy-execution', $message->key());
        self::assertSame('2026-11-13T10:00:00.000Z', $body->issued_at);
    }

    public function testTheStopCommandCarriesOnlyTheRun(): void
    {
        $message = $this->messages->stopCommand(RunId::fromString(RunFactory::RUN_ID));

        $body = json_decode($message->body(), false, 512, JSON_THROW_ON_ERROR);
        self::assertSame([], (new ContractSchemas())->errorsAgainstSchemaFile('run-command.schema.json', $body));
        self::assertSame('run.stop', $body->type);
        self::assertObjectNotHasProperty('strategy_id', $body);
    }

    public function testEveryCommandGetsItsOwnCommandId(): void
    {
        $first = $this->messages->stopCommand(RunId::fromString(RunFactory::RUN_ID));
        $second = $this->messages->stopCommand(RunId::fromString(RunFactory::RUN_ID));

        self::assertNotSame($first->messageId(), $second->messageId());
    }

    public function testAStateMessageFollowsTheSchemaForEveryState(): void
    {
        foreach (RunState::cases() as $state) {
            $change = new RunStateChanged(RunFactory::inState($state)->snapshot(), null);

            $body = json_decode($this->messages->stateChanged($change)->body(), false, 512, JSON_THROW_ON_ERROR);

            self::assertSame([], (new ContractSchemas())->errorsAgainstSchemaFile('run-message.schema.json', $body), $state->value);
        }
    }

    public function testAStateMessageIsKeyedByRunAndItsIdIsDerivedFromTheVersion(): void
    {
        $run = RunFactory::inState(RunState::Running);
        $change = $run->snapshot();

        $message = $this->messages->stateChanged(new RunStateChanged($change, RunState::Starting));

        self::assertSame(RunFactory::RUN_ID, $message->key());
        self::assertSame(OutgoingDestination::RunStates, $message->destination());
        self::assertSame($change->runId->deriveUuid('2'), $message->messageId());
        $body = json_decode($message->body(), true, 512, JSON_THROW_ON_ERROR);
        self::assertSame($message->messageId(), $body['message_id']);
        self::assertSame(2, $body['payload']['state_version']);
        self::assertSame(RunRepresentation::of($change), $body['payload']);
    }

    public function testARunOnEveryContractTimeframeFollowsTheSchemas(): void
    {
        $contracts = new ContractSchemas();
        foreach (Timeframe::cases() as $timeframe) {
            $run = RunFactory::starting(timeframe: $timeframe)->snapshot();

            $command = json_decode($this->messages->startCommand($run)->body(), false, 512, JSON_THROW_ON_ERROR);
            $representation = json_decode((string) json_encode(RunRepresentation::of($run)));

            self::assertSame($timeframe->value, $command->timeframe);
            self::assertSame([], $contracts->errorsAgainstSchemaFile('run-command.schema.json', $command), $timeframe->value);
            self::assertSame([], $contracts->errorsAgainstSchemaFile('run.schema.json', $representation), $timeframe->value);
            self::assertSame([], $contracts->errorsAgainstOpenApi('Run', $representation), $timeframe->value);
        }
    }

    public function testTheRepresentationOmitsWhatIsNotSetAndKeepsReasonAndTimes(): void
    {
        $starting = RunRepresentation::of(RunFactory::starting()->snapshot());
        $run = RunFactory::inState(RunState::Running);
        $run->markFailed(StateReason::ProcessExited, new DateTimeImmutable('2026-11-13T10:30:00Z'));
        $failed = RunRepresentation::of($run->snapshot());

        self::assertArrayNotHasKey('state_reason', $starting);
        self::assertArrayNotHasKey('started_at', $starting);
        self::assertArrayNotHasKey('stopped_at', $starting);
        self::assertSame('process_exited', $failed['state_reason']);
        self::assertSame('2026-11-13T10:30:00.000Z', $failed['stopped_at']);
        self::assertSame('2026-11-13T10:00:01.000Z', $failed['started_at']);
        self::assertSame([], (new ContractSchemas())->errorsAgainstSchemaFile('run.schema.json', json_decode((string) json_encode($failed))));
    }
}
