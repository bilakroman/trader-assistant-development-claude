<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Unit;

use PHPUnit\Framework\Attributes\DataProvider;
use PHPUnit\Framework\TestCase;
use StrategyManagement\Tests\Support\ContractSchemas;

/** Guards the validator the other tests rely on: it must accept the contract examples and reject the invalid ones. */
final class ContractSchemasTest extends TestCase
{
    #[DataProvider('validExamples')]
    public function testTheValidatorAcceptsTheContractExamples(string $example, string $schema): void
    {
        self::assertSame([], (new ContractSchemas())->errorsAgainstSchemaFile($schema, $this->example($example)));
    }

    /** @return iterable<string, array{string, string}> */
    public static function validExamples(): iterable
    {
        yield 'run' => ['run.running.json', 'run.schema.json'];
        yield 'stopped run' => ['run.stopped.json', 'run.schema.json'];
        yield 'state message' => ['run-message.state-changed.json', 'run-message.schema.json'];
        yield 'start command' => ['run-command.start.json', 'run-command.schema.json'];
        yield 'stop command' => ['run-command.stop.json', 'run-command.schema.json'];
        yield 'running status' => ['run-status.running.json', 'run-status.schema.json'];
        yield 'executor started' => ['run-status.executor-started.json', 'run-status.schema.json'];
        yield 'problem' => ['error.unauthorized.json', 'error.schema.json'];
    }

    #[DataProvider('invalidExamples')]
    public function testTheValidatorRejectsTheInvalidContractExamples(string $example, string $schema): void
    {
        self::assertNotSame([], (new ContractSchemas())->errorsAgainstSchemaFile($schema, $this->example($example)));
    }

    /** @return iterable<string, array{string, string}> */
    public static function invalidExamples(): iterable
    {
        yield 'unknown state' => ['invalid.run.unknown-state.json', 'run.schema.json'];
        yield 'start without timeframe' => ['invalid.run-command.start-without-timeframe.json', 'run-command.schema.json'];
        yield 'stop with strategy' => ['invalid.run-command.stop-with-strategy.json', 'run-command.schema.json'];
        yield 'status without state' => ['invalid.run-status.status-without-state.json', 'run-status.schema.json'];
        yield 'unknown error code' => ['invalid.error.unknown-code.json', 'error.schema.json'];
    }

    public function testTheValidatorRejectsARunWithAnUnexpectedField(): void
    {
        $run = $this->example('run.running.json');
        $run = (object) [...(array) $run, 'extra' => true];

        self::assertNotSame([], (new ContractSchemas())->errorsAgainstOpenApi('Run', $run));
    }

    private function example(string $file): object
    {
        return json_decode((string) file_get_contents((getenv('CONTRACTS_DIR') ?: '/contracts').'/examples/'.$file), false, 512, JSON_THROW_ON_ERROR);
    }
}
