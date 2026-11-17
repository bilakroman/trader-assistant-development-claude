<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Persistence;

use Doctrine\DBAL\Connection;
use Doctrine\DBAL\DriverManager;

/** Builds the database connection; no connection is opened until the first statement. */
final class ConnectionFactory
{
    public static function create(DatabaseSettings $settings): Connection
    {
        return DriverManager::getConnection($settings->toConnectionParameters());
    }
}
