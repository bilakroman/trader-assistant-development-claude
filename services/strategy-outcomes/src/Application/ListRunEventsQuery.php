<?php

declare(strict_types=1);

namespace StrategyOutcomes\Application;

use StrategyOutcomes\Domain\InvalidStrategyEvent;
use StrategyOutcomes\Domain\RunId;

/** Which page of the events of a run is wanted. */
final readonly class ListRunEventsQuery
{
    public const DEFAULT_LIMIT = 500;
    public const MAX_LIMIT = 1000;

    /** @param positive-int $limit */
    private function __construct(private RunId $runId, private int $afterSequence, private int $limit)
    {
    }

    /** Parses the raw values of an HTTP request; absent values take their defaults. */
    public static function fromRequestValues(string $runId, ?string $afterSequence, ?string $limit): self
    {
        try {
            $run = RunId::fromString($runId);
        } catch (InvalidStrategyEvent $error) {
            throw InvalidPageRequest::because($error->getMessage());
        }

        return self::of(
            $run,
            null === $afterSequence ? 0 : self::integer($afterSequence, 'after_sequence'),
            null === $limit ? self::DEFAULT_LIMIT : self::integer($limit, 'limit'),
        );
    }

    public static function of(RunId $runId, int $afterSequence, int $limit): self
    {
        if ($afterSequence < 0) {
            throw InvalidPageRequest::because('after_sequence must not be negative');
        }
        if ($limit < 1 || $limit > self::MAX_LIMIT) {
            throw InvalidPageRequest::because(sprintf('limit must be between 1 and %d', self::MAX_LIMIT));
        }

        return new self($runId, $afterSequence, $limit);
    }

    private static function integer(string $value, string $name): int
    {
        if (1 !== preg_match('/^-?\d{1,15}$/D', $value)) {
            throw InvalidPageRequest::because(sprintf('%s must be an integer', $name));
        }

        return (int) $value;
    }

    public function runId(): RunId
    {
        return $this->runId;
    }

    public function afterSequence(): int
    {
        return $this->afterSequence;
    }

    /** @return positive-int */
    public function limit(): int
    {
        return $this->limit;
    }
}
