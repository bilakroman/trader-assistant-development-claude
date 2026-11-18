<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Logging;

use DateTimeZone;
use Monolog\Formatter\FormatterInterface;
use Monolog\LogRecord;
use Throwable;

/** One JSON object per line with `timestamp`, `level`, `service`, `message` and, when known, `correlation_id`. */
final readonly class JsonLineFormatter implements FormatterInterface
{
    private const RESERVED = ['timestamp', 'level', 'service', 'message', 'correlation_id'];

    public function __construct(private string $service)
    {
    }

    public function format(LogRecord $record): string
    {
        $line = [
            'timestamp' => $record->datetime->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d\TH:i:s.v\Z'),
            'level' => strtolower($record->level->getName()),
            'service' => $this->service,
            'message' => $record->message,
        ];
        if (isset($record->extra['correlation_id'])) {
            $line['correlation_id'] = $record->extra['correlation_id'];
        }
        foreach ($record->context as $name => $value) {
            $line[in_array($name, self::RESERVED, true) ? 'context_'.$name : $name] = $this->plain($value);
        }

        return json_encode($line, JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_INVALID_UTF8_SUBSTITUTE | JSON_PARTIAL_OUTPUT_ON_ERROR)."\n";
    }

    public function formatBatch(array $records): string
    {
        return implode('', array_map($this->format(...), $records));
    }

    private function plain(mixed $value): mixed
    {
        if ($value instanceof Throwable) {
            return $value::class.': '.$value->getMessage();
        }

        return is_scalar($value) || null === $value || is_array($value) ? $value : get_debug_type($value);
    }
}
