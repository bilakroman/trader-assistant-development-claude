<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use StrategyOutcomes\Adapters\Config\Environment;

/** Settings of the integration tests: the compose services and the secret files mounted at SECRETS_DIR. */
final class IntegrationEnvironment
{
    public static function forGroup(string $groupId): Environment
    {
        $secrets = getenv('SECRETS_DIR') ?: '/run/secrets';

        return new Environment([
            'DATABASE_HOST' => getenv('DATABASE_HOST') ?: 'postgres',
            'DATABASE_NAME' => 'strategy_outcomes',
            'DATABASE_USER' => 'strategy_outcomes',
            'DATABASE_PASSWORD_FILE' => $secrets.'/db_strategy_outcomes_password',
            'KAFKA_BOOTSTRAP' => getenv('KAFKA_BOOTSTRAP') ?: 'kafka:9092',
            'KAFKA_USERNAME' => 'strategy-outcomes',
            'KAFKA_PASSWORD_FILE' => $secrets.'/kafka_strategy_outcomes_password',
            'KAFKA_GROUP_ID' => $groupId,
        ]);
    }

    /** Process environment variables for booting the real kernel against the compose database. */
    public static function exportForKernel(): void
    {
        $secrets = getenv('SECRETS_DIR') ?: '/run/secrets';
        putenv('DATABASE_HOST='.(getenv('DATABASE_HOST') ?: 'postgres'));
        putenv('DATABASE_NAME=strategy_outcomes');
        putenv('DATABASE_USER=strategy_outcomes');
        putenv('DATABASE_PASSWORD_FILE='.$secrets.'/db_strategy_outcomes_password');
        putenv('METRICS_STORAGE=memory');
        putenv('LOG_LEVEL=error');
    }

    public static function producerPasswordFile(): string
    {
        return (getenv('SECRETS_DIR') ?: '/run/secrets').'/kafka_strategy_execution_password';
    }

    public static function bootstrap(): string
    {
        return getenv('KAFKA_BOOTSTRAP') ?: 'kafka:9092';
    }
}
