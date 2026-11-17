<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use StrategyManagement\Adapters\Config\Environment;

/** Settings of the integration tests: the compose services and the secret files mounted at SECRETS_DIR. */
final class IntegrationEnvironment
{
    public static function forGroup(string $groupId): Environment
    {
        $secrets = getenv('SECRETS_DIR') ?: '/run/secrets';

        return new Environment([
            'DATABASE_HOST' => getenv('DATABASE_HOST') ?: 'postgres',
            'DATABASE_NAME' => 'strategy_management',
            'DATABASE_USER' => 'strategy_management',
            'DATABASE_PASSWORD_FILE' => $secrets.'/db_strategy_management_password',
            'KAFKA_BOOTSTRAP' => getenv('KAFKA_BOOTSTRAP') ?: 'kafka:9092',
            'KAFKA_USERNAME' => 'strategy-management',
            'KAFKA_PASSWORD_FILE' => $secrets.'/kafka_strategy_management_password',
            'KAFKA_GROUP_ID' => $groupId,
            'RABBITMQ_URL_HOST' => getenv('RABBITMQ_URL_HOST') ?: 'rabbitmq',
            'RABBITMQ_USERNAME' => 'strategy-management',
            'RABBITMQ_PASSWORD_FILE' => $secrets.'/rabbitmq_strategy_management_password',
        ]);
    }

    /** The executor's account: the peer of the service on the broker. */
    public static function executorAmqp(): Environment
    {
        $secrets = getenv('SECRETS_DIR') ?: '/run/secrets';

        return new Environment([
            'RABBITMQ_URL_HOST' => getenv('RABBITMQ_URL_HOST') ?: 'rabbitmq',
            'RABBITMQ_USERNAME' => 'strategy-execution',
            'RABBITMQ_PASSWORD_FILE' => $secrets.'/rabbitmq_strategy_execution_password',
            'RABBITMQ_STATUS_QUEUE' => 'strategy-execution.commands',
            'RABBITMQ_COMMANDS_EXCHANGE' => 'run.status',
        ]);
    }

    public static function adminPasswordFile(): string
    {
        return (getenv('SECRETS_DIR') ?: '/run/secrets').'/rabbitmq_admin_password';
    }

    /** Process environment variables for booting the real kernel against the compose database. */
    public static function exportForKernel(): void
    {
        $secrets = getenv('SECRETS_DIR') ?: '/run/secrets';
        putenv('DATABASE_HOST='.(getenv('DATABASE_HOST') ?: 'postgres'));
        putenv('DATABASE_NAME=strategy_management');
        putenv('DATABASE_USER=strategy_management');
        putenv('DATABASE_PASSWORD_FILE='.$secrets.'/db_strategy_management_password');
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
