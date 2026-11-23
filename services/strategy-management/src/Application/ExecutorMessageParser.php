<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use JsonException;
use StrategyManagement\Domain\InvalidRunValue;
use StrategyManagement\Domain\RunId;
use StrategyManagement\Domain\StateReason;

/** Enforces run-status.schema.json on the body of a message from the executor. */
final class ExecutorMessageParser
{
    private const UUID_PATTERN = '/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/Di';
    private const TIMESTAMP_PATTERN = '/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$/D';
    private const PRODUCER = 'strategy-execution';
    private const STATUS = 'run.status';
    private const STARTED = 'executor.started';
    private const BASE_FIELDS = ['message_id', 'type', 'schema_version', 'occurred_at', 'producer', 'executor_instance_id'];
    private const STATUS_FIELDS = ['run_id', 'state', 'reason', 'command_id', 'detail'];
    private const STATUS_REASONS = ['user_request', 'shutdown', 'process_exited', 'data_rewound', 'start_rejected'];
    private const MAX_DETAIL_LENGTH = 500;

    /** @throws InvalidExecutorMessage */
    public function parse(string $body): ExecutorMessage
    {
        try {
            $message = json_decode($body, true, 16, JSON_THROW_ON_ERROR);
        } catch (JsonException) {
            throw InvalidExecutorMessage::because('the body is not valid JSON');
        }
        if (!is_array($message) || array_is_list($message)) {
            throw InvalidExecutorMessage::because('the body is not a JSON object');
        }
        $this->requireBaseFields($message);
        $messageId = (string) $message['message_id'];

        return match ($message['type']) {
            self::STARTED => $this->started($message, $messageId),
            self::STATUS => $this->status($message, $messageId),
            default => throw InvalidExecutorMessage::because('type must be run.status or executor.started'),
        };
    }

    /** The identifier to log for a body that failed validation, when it has one. */
    public function identifierOf(string $body): string
    {
        $message = json_decode($body, true, 16);
        if (is_array($message)) {
            foreach (['message_id', 'command_id'] as $field) {
                if (isset($message[$field]) && is_string($message[$field]) && 1 === preg_match(self::UUID_PATTERN, $message[$field])) {
                    return $message[$field];
                }
            }
        }

        return 'unknown';
    }

    /** @param array<mixed> $message */
    private function requireBaseFields(array $message): void
    {
        foreach (self::BASE_FIELDS as $field) {
            if (!array_key_exists($field, $message)) {
                throw InvalidExecutorMessage::because(sprintf('%s is required', $field));
            }
        }
        $this->requireUuid($message, 'message_id');
        $this->requireUuid($message, 'executor_instance_id');
        if (1 !== $message['schema_version'] && 1.0 !== $message['schema_version']) {
            throw InvalidExecutorMessage::because('schema_version must be 1');
        }
        if (self::PRODUCER !== $message['producer']) {
            throw InvalidExecutorMessage::because('producer must be strategy-execution');
        }
        $this->requireTimestamp($message, 'occurred_at');
    }

    /** @param array<mixed> $message */
    private function started(array $message, string $messageId): ExecutorStarted
    {
        $this->requireOnly($message, self::BASE_FIELDS);

        return new ExecutorStarted($messageId);
    }

    /** @param array<mixed> $message */
    private function status(array $message, string $messageId): ExecutorStatus
    {
        $this->requireOnly($message, [...self::BASE_FIELDS, ...self::STATUS_FIELDS]);
        foreach (['run_id', 'state'] as $field) {
            if (!array_key_exists($field, $message)) {
                throw InvalidExecutorMessage::because(sprintf('%s is required', $field));
            }
        }
        $this->requireUuid($message, 'run_id');
        $state = is_string($message['state']) ? ExecutorState::tryFrom($message['state']) : null;
        if (null === $state) {
            throw InvalidExecutorMessage::because('state must be running, stopped or failed');
        }
        if (array_key_exists('command_id', $message)) {
            $this->requireUuid($message, 'command_id');
        }
        if (array_key_exists('detail', $message) && (!is_string($message['detail']) || mb_strlen($message['detail']) > self::MAX_DETAIL_LENGTH)) {
            throw InvalidExecutorMessage::because('detail must be text of at most 500 characters');
        }

        try {
            return new ExecutorStatus($messageId, RunId::fromString((string) $message['run_id']), $state, $this->reasonOf($message));
        } catch (InvalidRunValue $error) {
            throw InvalidExecutorMessage::because($error->getMessage());
        }
    }

    /** @param array<mixed> $message */
    private function reasonOf(array $message): ?StateReason
    {
        if (!array_key_exists('reason', $message)) {
            return null;
        }
        $reason = $message['reason'];
        if (!is_string($reason) || !in_array($reason, self::STATUS_REASONS, true)) {
            throw InvalidExecutorMessage::because('reason is not one of user_request, shutdown, process_exited, data_rewound, start_rejected');
        }

        return StateReason::from($reason);
    }

    /**
     * @param array<mixed> $message
     * @param list<string> $allowed
     */
    private function requireOnly(array $message, array $allowed): void
    {
        $unknown = array_diff(array_map('strval', array_keys($message)), $allowed);
        if ([] !== $unknown) {
            throw InvalidExecutorMessage::because(sprintf('unexpected field %s', (string) reset($unknown)));
        }
    }

    /** @param array<mixed> $message */
    private function requireUuid(array $message, string $field): void
    {
        if (!is_string($message[$field]) || 1 !== preg_match(self::UUID_PATTERN, $message[$field])) {
            throw InvalidExecutorMessage::because(sprintf('%s must be a UUID', $field));
        }
    }

    private function isCalendarInstant(string $value): bool
    {
        $parsed = date_parse($value);

        return 0 === $parsed['error_count'] && 0 === $parsed['warning_count'];
    }

    /** @param array<mixed> $message */
    private function requireTimestamp(array $message, string $field): void
    {
        $value = $message[$field];
        if (!is_string($value) || 1 !== preg_match(self::TIMESTAMP_PATTERN, $value) || !$this->isCalendarInstant($value)) {
            throw InvalidExecutorMessage::because(sprintf('%s must be a UTC timestamp ending in Z', $field));
        }
    }
}
