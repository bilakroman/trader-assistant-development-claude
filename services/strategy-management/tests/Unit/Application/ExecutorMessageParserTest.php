<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit\Application;

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use StrategyManagement\Application\ExecutorMessageParser;
use StrategyManagement\Application\ExecutorStarted;
use StrategyManagement\Application\ExecutorState;
use StrategyManagement\Application\ExecutorStatus;
use StrategyManagement\Application\InvalidExecutorMessage;
use StrategyManagement\Domain\StateReason;
use StrategyManagement\Tests\Support\ContractSchemas;

final class ExecutorMessageParserTest extends TestCase
{
    private const MESSAGE_ID = 'c5a6e3f4-9dab-4b0c-9e2f-3a4b5c6d7e8f';
    private const RUN_ID = '6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11';
    private const INSTANCE_ID = 'd6b7f4a5-0ebc-4c1d-8f3a-4b5c6d7e8f90';

    public function testTheRunningExampleOfTheContractIsParsed(): void
    {
        $message = (new ExecutorMessageParser())->parse($this->contractExample('run-status.running.json'));

        self::assertInstanceOf(ExecutorStatus::class, $message);
        self::assertSame(ExecutorState::Running, $message->state());
        self::assertSame(self::RUN_ID, $message->runId()->toString());
        self::assertNull($message->reason());
        self::assertSame(self::MESSAGE_ID, $message->messageId());
    }

    public function testTheExecutorStartedExampleOfTheContractIsParsed(): void
    {
        $message = (new ExecutorMessageParser())->parse($this->contractExample('run-status.executor-started.json'));

        self::assertInstanceOf(ExecutorStarted::class, $message);
        self::assertSame('e7c8a5b6-1fcd-4d2e-9a4b-5c6d7e8f9a01', $message->messageId());
    }

    public function testAStatusKeepsItsReason(): void
    {
        $body = $this->statusBody(['state' => 'stopped', 'reason' => 'shutdown', 'detail' => 'SIGTERM', 'command_id' => self::MESSAGE_ID]);

        $message = (new ExecutorMessageParser())->parse($body);

        self::assertInstanceOf(ExecutorStatus::class, $message);
        self::assertSame(StateReason::Shutdown, $message->reason());
    }

    public function testTheInvalidExamplesOfTheContractAreRejected(): void
    {
        $this->expectException(InvalidExecutorMessage::class);

        (new ExecutorMessageParser())->parse($this->contractExample('invalid.run-status.status-without-state.json'));
    }

    /**
     * The parser must agree with run-status.schema.json: whatever the schema rejects it rejects, and what the
     * schema accepts it accepts.
     *
     * @param array<string, mixed> $message
     */
    #[DataProvider('messages')]
    public function testTheParserAgreesWithTheSchema(array $message, bool $valid): void
    {
        $body = json_encode($message, JSON_THROW_ON_ERROR);
        $schemaErrors = (new ContractSchemas())->errorsAgainstSchemaFile('run-status.schema.json', json_decode($body, false, 512, JSON_THROW_ON_ERROR));

        self::assertSame($valid, [] === $schemaErrors, 'the test case itself disagrees with the schema: '.implode(', ', $schemaErrors));
        try {
            (new ExecutorMessageParser())->parse($body);
            self::assertTrue($valid, 'the parser accepted a message the schema rejects');
        } catch (InvalidExecutorMessage $error) {
            self::assertFalse($valid, 'the parser rejected a valid message: '.$error->getMessage());
        }
    }

    /** @return iterable<string, array{array<string, mixed>, bool}> */
    public static function messages(): iterable
    {
        $status = self::statusFields();
        $started = self::startedFields();
        yield 'running' => [$status, true];
        yield 'stopped with reason' => [[...$status, 'state' => 'stopped', 'reason' => 'user_request'], true];
        yield 'failed with reason and detail' => [[...$status, 'state' => 'failed', 'reason' => 'start_rejected', 'detail' => 'capacity reached'], true];
        yield 'failed with data_rewound' => [[...$status, 'state' => 'failed', 'reason' => 'data_rewound'], true];
        yield 'executor started' => [$started, true];
        yield 'timestamp without fraction' => [[...$status, 'occurred_at' => '2026-11-20T10:00:01Z'], true];
        yield 'uppercase uuid' => [[...$status, 'run_id' => strtoupper(self::RUN_ID)], true];
        yield 'missing run_id' => [self::without($status, 'run_id'), false];
        yield 'missing state' => [self::without($status, 'state'), false];
        yield 'unknown state' => [[...$status, 'state' => 'paused'], false];
        yield 'unknown reason' => [[...$status, 'state' => 'failed', 'reason' => 'start_timeout'], false];
        yield 'reason not text' => [[...$status, 'reason' => 5], false];
        yield 'run_id not a uuid' => [[...$status, 'run_id' => 'latest'], false];
        yield 'message_id not a uuid' => [[...$status, 'message_id' => '1234'], false];
        yield 'command_id not a uuid' => [[...$status, 'command_id' => 'x'], false];
        yield 'detail too long' => [[...$status, 'detail' => str_repeat('x', 501)], false];
        yield 'detail not text' => [[...$status, 'detail' => 5], false];
        yield 'other producer' => [[...$status, 'producer' => 'gateway'], false];
        yield 'other schema version' => [[...$status, 'schema_version' => 2], false];
        yield 'timestamp without Z' => [[...$status, 'occurred_at' => '2026-11-20T10:00:01+00:00'], false];
        yield 'timestamp not a date' => [[...$status, 'occurred_at' => 'yesterdayZ'], false];
        yield 'unknown type' => [[...$status, 'type' => 'run.paused'], false];
        yield 'unknown field' => [[...$status, 'extra' => 1], false];
        yield 'missing instance id' => [self::without($status, 'executor_instance_id'), false];
        yield 'executor started with run_id' => [[...$started, 'run_id' => self::RUN_ID], false];
        yield 'executor started with state' => [[...$started, 'state' => 'running'], false];
        yield 'executor started with unknown field' => [[...$started, 'extra' => 1], false];
    }

    #[DataProvider('bodiesThatAreNotMessages')]
    public function testABodyThatIsNotAMessageObjectIsRejected(string $body): void
    {
        $this->expectException(InvalidExecutorMessage::class);

        (new ExecutorMessageParser())->parse($body);
    }

    /** @return iterable<string, array{string}> */
    public static function bodiesThatAreNotMessages(): iterable
    {
        yield 'not json' => ['{"message_id":'];
        yield 'empty' => [''];
        yield 'a list' => ['[1,2]'];
        yield 'a string' => ['"run.status"'];
        yield 'an empty list' => ['[]'];
    }

    public function testTheIdentifierOfAFailedBodyIsTheMessageIdOrTheCommandId(): void
    {
        $parser = new ExecutorMessageParser();

        self::assertSame(self::MESSAGE_ID, $parser->identifierOf('{"message_id":"'.self::MESSAGE_ID.'","type":"nope"}'));
        self::assertSame(self::INSTANCE_ID, $parser->identifierOf('{"command_id":"'.self::INSTANCE_ID.'"}'));
        self::assertSame('unknown', $parser->identifierOf('not json'));
        self::assertSame('unknown', $parser->identifierOf('{"message_id":"<script>"}'));
    }

    private function contractExample(string $file): string
    {
        return (string) file_get_contents((getenv('CONTRACTS_DIR') ?: '/contracts').'/examples/'.$file);
    }

    /** @param array<string, mixed> $overrides */
    private function statusBody(array $overrides): string
    {
        return json_encode([...self::statusFields(), ...$overrides], JSON_THROW_ON_ERROR);
    }

    /** @return array<string, mixed> */
    private static function statusFields(): array
    {
        return [
            'message_id' => self::MESSAGE_ID,
            'type' => 'run.status',
            'schema_version' => 1,
            'occurred_at' => '2026-11-20T10:00:01.470Z',
            'producer' => 'strategy-execution',
            'executor_instance_id' => self::INSTANCE_ID,
            'run_id' => self::RUN_ID,
            'state' => 'running',
        ];
    }

    /** @return array<string, mixed> */
    private static function startedFields(): array
    {
        return [
            'message_id' => self::MESSAGE_ID,
            'type' => 'executor.started',
            'schema_version' => 1,
            'occurred_at' => '2026-11-20T10:00:01.470Z',
            'producer' => 'strategy-execution',
            'executor_instance_id' => self::INSTANCE_ID,
        ];
    }

    /**
     * @param array<string, mixed> $fields
     *
     * @return array<string, mixed>
     */
    private static function without(array $fields, string $name): array
    {
        unset($fields[$name]);

        return $fields;
    }
}
