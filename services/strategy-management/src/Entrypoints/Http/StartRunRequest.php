<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Http;

use JsonException;

/** The body of `POST /api/v1/runs`: an object with exactly one field, `instrument`. */
final readonly class StartRunRequest
{
    private function __construct(private string $instrument)
    {
    }

    /** @throws InvalidRequestBody */
    public static function fromBody(string $body): self
    {
        try {
            $data = json_decode($body, true, 8, JSON_THROW_ON_ERROR);
        } catch (JsonException) {
            throw InvalidRequestBody::because('the body must be a JSON object');
        }
        if (!is_array($data) || array_is_list($data) && [] !== $data) {
            throw InvalidRequestBody::because('the body must be a JSON object');
        }
        if (!array_key_exists('instrument', $data) || !is_string($data['instrument'])) {
            throw InvalidRequestBody::because('instrument is required and must be text');
        }
        if (1 !== count($data)) {
            throw InvalidRequestBody::because('only instrument is accepted');
        }

        return new self($data['instrument']);
    }

    public function instrument(): string
    {
        return $this->instrument;
    }
}
