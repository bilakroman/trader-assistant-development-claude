<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Unit;

use PHPUnit\Framework\TestCase;
use StrategyOutcomes\Tests\Support\ContractSchemas;

/** Guards the validator the HTTP tests rely on: it must reject what the contracts reject. */
final class ContractSchemasTest extends TestCase
{
    public function testTheValidatorRejectsAnErrorWithAnUnknownCode(): void
    {
        $example = json_decode((string) file_get_contents((getenv('CONTRACTS_DIR') ?: '/contracts').'/examples/invalid.error.unknown-code.json'));

        self::assertNotSame([], (new ContractSchemas())->errorsAgainstSchemaFile('error.schema.json', $example));
    }

    public function testTheValidatorRejectsAPageWithAnUnexpectedField(): void
    {
        $page = json_decode('{"items":[],"next_after_sequence":null,"total":0}');

        self::assertNotSame([], (new ContractSchemas())->errorsAgainstOpenApi('EventPage', $page));
    }

    public function testTheValidatorRejectsAnEventWithANumericPrice(): void
    {
        $event = json_decode('{"event_id":"7c9e6679-7425-50de-944b-e07fc1f90ae7","run_id":"3fa85f64-5717-4562-b3fc-2c963f66afa6","strategy_id":"x","sequence":1,"event_time":"2026-01-05T05:04:00Z","type":"MARKER","content":{"text":"1"},"details":{"price":1.5}}');

        self::assertNotSame([], (new ContractSchemas())->errorsAgainstOpenApi('StrategyEvent', $event));
    }
}
