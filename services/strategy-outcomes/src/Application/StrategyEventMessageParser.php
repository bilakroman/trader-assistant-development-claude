<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use JsonException;
use stdClass;
use StrategyOutcomes\Domain\EventDetails;
use StrategyOutcomes\Domain\EventId;
use StrategyOutcomes\Domain\EventText;
use StrategyOutcomes\Domain\EventTime;
use StrategyOutcomes\Domain\EventType;
use StrategyOutcomes\Domain\InvalidStrategyEvent;
use StrategyOutcomes\Domain\RunId;
use StrategyOutcomes\Domain\Sequence;
use StrategyOutcomes\Domain\StrategyEvent;
use StrategyOutcomes\Domain\StrategyId;

/** Turns the value of a `strategy.events.v1` message into a strategy event, enforcing the message contract. */
final class StrategyEventMessageParser
{
    private const MESSAGE_FIELDS = ['message_id', 'type', 'schema_version', 'produced_at', 'producer', 'payload'];
    private const PAYLOAD_REQUIRED = ['event_id', 'run_id', 'strategy_id', 'sequence', 'event_time', 'type', 'content'];
    private const PAYLOAD_FIELDS = [...self::PAYLOAD_REQUIRED, 'details'];
    private const MESSAGE_TYPE = 'strategy.event';
    private const SCHEMA_VERSION = 1;
    private const PRODUCER = 'strategy-execution';

    /** @throws InvalidEventMessage */
    public function parse(string $value): StrategyEvent
    {
        $message = $this->decode($value);
        $this->assertExactFields($message, self::MESSAGE_FIELDS, self::MESSAGE_FIELDS, 'message');
        $values = get_object_vars($message);
        if (self::MESSAGE_TYPE !== $values['type'] || self::SCHEMA_VERSION !== $values['schema_version'] || self::PRODUCER !== $values['producer']) {
            throw InvalidEventMessage::because('type, schema_version or producer has an unexpected value');
        }
        $this->assertTimestamp($values['produced_at']);
        $payload = $values['payload'];
        if (!$payload instanceof stdClass) {
            throw InvalidEventMessage::because('payload must be an object');
        }

        try {
            $event = $this->buildEvent($payload);
        } catch (InvalidStrategyEvent $error) {
            throw InvalidEventMessage::because($error->getMessage(), $error);
        }
        if (!is_string($values['message_id']) || !EventId::fromString($values['message_id'])->equals($event->eventId())) {
            throw InvalidEventMessage::because('message_id must equal payload.event_id');
        }

        return $event;
    }

    private function decode(string $value): stdClass
    {
        try {
            $message = json_decode($value, false, 64, JSON_THROW_ON_ERROR | JSON_BIGINT_AS_STRING);
        } catch (JsonException $error) {
            throw InvalidEventMessage::because('the value is not valid JSON', $error);
        }
        if (!$message instanceof stdClass) {
            throw InvalidEventMessage::because('the value is not a JSON object');
        }

        return $message;
    }

    /** @throws InvalidStrategyEvent|InvalidEventMessage */
    private function buildEvent(stdClass $payload): StrategyEvent
    {
        $this->assertExactFields($payload, self::PAYLOAD_REQUIRED, self::PAYLOAD_FIELDS, 'payload');
        $values = get_object_vars($payload);

        return new StrategyEvent(
            EventId::fromString($this->string($values['event_id'], 'event_id')),
            RunId::fromString($this->string($values['run_id'], 'run_id')),
            StrategyId::fromString($this->string($values['strategy_id'], 'strategy_id')),
            Sequence::of($this->integer($values['sequence'], 'sequence')),
            EventTime::fromString($this->string($values['event_time'], 'event_time')),
            EventType::fromString($this->string($values['type'], 'type')),
            $this->text($values['content']),
            $this->details($values['details'] ?? null),
        );
    }

    /** @throws InvalidStrategyEvent|InvalidEventMessage */
    private function text(mixed $content): EventText
    {
        if (!$content instanceof stdClass) {
            throw InvalidEventMessage::because('content must be an object');
        }
        $this->assertExactFields($content, ['text'], ['text'], 'content');

        return EventText::fromString($this->string($content->text, 'content.text'));
    }

    /** @throws InvalidStrategyEvent|InvalidEventMessage */
    private function details(mixed $details): ?EventDetails
    {
        if (null === $details) {
            return null;
        }
        if (!$details instanceof stdClass) {
            throw InvalidEventMessage::because('details must be an object');
        }

        return EventDetails::fromDecoded($details);
    }

    /**
     * @param list<string> $required
     * @param list<string> $allowed
     */
    private function assertExactFields(stdClass $object, array $required, array $allowed, string $where): void
    {
        $names = array_map('strval', array_keys(get_object_vars($object)));
        $missing = array_diff($required, $names);
        if ([] !== $missing) {
            throw InvalidEventMessage::because(sprintf('%s lacks the field %s', $where, reset($missing)));
        }
        $unknown = array_diff($names, $allowed);
        if ([] !== $unknown) {
            throw InvalidEventMessage::because(sprintf('%s has the unknown field %s', $where, reset($unknown)));
        }
    }

    private function assertTimestamp(mixed $value): void
    {
        try {
            EventTime::fromString($this->string($value, 'produced_at'));
        } catch (InvalidStrategyEvent $error) {
            throw InvalidEventMessage::because('produced_at is not a UTC timestamp', $error);
        }
    }

    private function string(mixed $value, string $name): string
    {
        return is_string($value) ? $value : throw InvalidEventMessage::because(sprintf('%s must be a string', $name));
    }

    private function integer(mixed $value, string $name): int
    {
        return is_int($value) ? $value : throw InvalidEventMessage::because(sprintf('%s must be an integer', $name));
    }
}
