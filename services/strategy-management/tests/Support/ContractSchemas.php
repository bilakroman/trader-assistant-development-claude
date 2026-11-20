<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use Opis\JsonSchema\Validator;
use RuntimeException;
use Symfony\Component\Yaml\Yaml;

/** Validates data against the authoritative contract files mounted at CONTRACTS_DIR (default /contracts). */
final class ContractSchemas
{
    private const SCHEMA_BASE = 'https://trader-assistant.local/contracts/v1/';
    private const OPENAPI_ID = 'https://trader-assistant.local/openapi/strategy-management';

    private readonly Validator $validator;

    public function __construct()
    {
        $directory = getenv('CONTRACTS_DIR') ?: '/contracts';
        $this->validator = new Validator();
        foreach (glob($directory.'/schemas/*.schema.json') ?: [] as $file) {
            $this->validator->resolver()?->registerFile(self::SCHEMA_BASE.basename($file), $file);
        }
        $openapi = $directory.'/openapi/strategy-management.openapi.yaml';
        if (!is_file($openapi)) {
            throw new RuntimeException('the contract files are not mounted at '.$directory);
        }
        $document = json_decode((string) json_encode(Yaml::parseFile($openapi)), false, 512, JSON_THROW_ON_ERROR);
        $this->validator->resolver()?->registerRaw($document, self::OPENAPI_ID);
    }

    /** @return list<string> the validation errors, empty when the data is valid */
    public function errorsAgainstSchemaFile(string $schemaFile, mixed $data): array
    {
        return $this->errors(self::SCHEMA_BASE.$schemaFile, $data);
    }

    /** @return list<string> the validation errors, empty when the data is valid */
    public function errorsAgainstOpenApi(string $component, mixed $data): array
    {
        return $this->errors(self::OPENAPI_ID.'#/components/schemas/'.$component, $data);
    }

    /** @return list<string> */
    private function errors(string $schema, mixed $data): array
    {
        $result = $this->validator->validate($data, $schema);
        if ($result->isValid()) {
            return [];
        }
        $error = $result->error();

        return [null === $error ? 'invalid' : $error->message().' at /'.implode('/', $error->data()->fullPath())];
    }
}
