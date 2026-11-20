<?php

declare(strict_types=1);

namespace StrategyOutcomes\Domain;

use JsonException;
use stdClass;

/**
 * Optional attributes of an event. Known attributes are validated; unknown ones are kept exactly as received.
 * The JSON text is held in canonical form (compact, unescaped slashes and unicode) so the value is immutable.
 */
final readonly class EventDetails
{
    private const DECIMAL_PATTERN = '/^-?[0-9]+(\.[0-9]+)?$/D';
    private const INSTRUMENT_PATTERN = '/^[A-Z0-9]{3,12}$/D';
    private const TIMEFRAMES = ['M1', 'M5', 'M15'];
    private const DECIMAL_ATTRIBUTES = ['price', 'stop_loss', 'take_profit'];

    private function __construct(private string $json)
    {
    }

    /** @param stdClass $attributes the decoded JSON object, decoded without associative arrays and with big integers as strings */
    public static function fromDecoded(stdClass $attributes): self
    {
        self::assertKnownAttributes($attributes);
        try {
            return new self(json_encode($attributes, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION));
        } catch (JsonException) {
            throw InvalidStrategyEvent::because('details cannot be represented as JSON');
        }
    }

    /** Rebuilds the details from the JSON text this class produced earlier. */
    public static function fromStoredJson(string $json): self
    {
        try {
            $decoded = json_decode($json, false, 512, JSON_THROW_ON_ERROR | JSON_BIGINT_AS_STRING);
        } catch (JsonException) {
            throw InvalidStrategyEvent::because('stored details are not valid JSON');
        }
        if (!$decoded instanceof stdClass) {
            throw InvalidStrategyEvent::because('stored details are not a JSON object');
        }

        return self::fromDecoded($decoded);
    }

    public function toJson(): string
    {
        return $this->json;
    }

    /** The attributes as a decoded JSON object, ready to be encoded into a response. */
    public function toObject(): stdClass
    {
        $decoded = json_decode($this->json, false, 512, JSON_BIGINT_AS_STRING);
        assert($decoded instanceof stdClass);

        return $decoded;
    }

    private static function assertKnownAttributes(stdClass $attributes): void
    {
        $values = get_object_vars($attributes);
        if (array_key_exists('instrument', $values) && (!is_string($values['instrument']) || 1 !== preg_match(self::INSTRUMENT_PATTERN, $values['instrument']))) {
            throw InvalidStrategyEvent::because('details.instrument is not an instrument code');
        }
        if (array_key_exists('timeframe', $values) && !in_array($values['timeframe'], self::TIMEFRAMES, true)) {
            throw InvalidStrategyEvent::because('details.timeframe is not a known timeframe');
        }
        foreach (self::DECIMAL_ATTRIBUTES as $name) {
            if (array_key_exists($name, $values) && (!is_string($values[$name]) || 1 !== preg_match(self::DECIMAL_PATTERN, $values[$name]))) {
                throw InvalidStrategyEvent::because(sprintf('details.%s must be a decimal string', $name));
            }
        }
    }
}
