<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Http;

use RuntimeException;

/** The request body does not have the shape of the OpenAPI document. */
final class InvalidRequestBody extends RuntimeException
{
    public static function because(string $reason): self
    {
        return new self($reason);
    }
}
