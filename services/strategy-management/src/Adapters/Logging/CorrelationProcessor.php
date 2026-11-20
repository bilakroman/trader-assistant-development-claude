<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Logging;

use Monolog\LogRecord;
use Monolog\Processor\ProcessorInterface;

/** Adds the correlation id of the current request to every log record. */
final readonly class CorrelationProcessor implements ProcessorInterface
{
    public function __construct(private CorrelationContext $context)
    {
    }

    public function __invoke(LogRecord $record): LogRecord
    {
        $correlationId = $this->context->current();
        if (null === $correlationId) {
            return $record;
        }

        return $record->with(extra: [...$record->extra, 'correlation_id' => $correlationId]);
    }
}
