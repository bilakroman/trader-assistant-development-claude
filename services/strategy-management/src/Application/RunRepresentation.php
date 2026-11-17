<?php

declare(strict_types=1);

namespace StrategyManagement\Application;

use DateTimeImmutable;
use DateTimeZone;
use StrategyManagement\Domain\RunSnapshot;

/** A run as run.schema.json defines it: the body of the REST API and the payload of the run stream. */
final readonly class RunRepresentation
{
    private const TIME_FORMAT = 'Y-m-d\TH:i:s.v\Z';

    /** @return array<string, int|string> */
    public static function of(RunSnapshot $run): array
    {
        $body = [
            'run_id' => $run->runId->toString(),
            'strategy_id' => $run->strategyId->toString(),
            'instrument' => $run->instrument->toString(),
            'timeframe' => $run->timeframe->value,
            'mode' => $run->mode->value,
            'state' => $run->state->value,
        ];
        if (null !== $run->stateReason) {
            $body['state_reason'] = $run->stateReason->value;
        }
        $body['state_version'] = $run->stateVersion->toInt();
        $body['created_at'] = self::time($run->createdAt);
        if (null !== $run->startedAt) {
            $body['started_at'] = self::time($run->startedAt);
        }
        if (null !== $run->stoppedAt) {
            $body['stopped_at'] = self::time($run->stoppedAt);
        }
        $body['updated_at'] = self::time($run->updatedAt);

        return $body;
    }

    private static function time(DateTimeImmutable $time): string
    {
        return $time->setTimezone(new DateTimeZone('UTC'))->format(self::TIME_FORMAT);
    }
}
