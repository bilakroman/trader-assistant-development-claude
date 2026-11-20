<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints;

/** Status, media type and body of an operational endpoint, independent of the server that sends it. */
final readonly class EndpointResponse
{
    public function __construct(private int $status, private string $contentType, private string $body)
    {
    }

    public function status(): int
    {
        return $this->status;
    }

    public function contentType(): string
    {
        return $this->contentType;
    }

    public function body(): string
    {
        return $this->body;
    }
}
