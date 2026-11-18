<?php

declare(strict_types=1);

namespace StrategyManagement\Adapters\Persistence;

use StrategyManagement\Adapters\Config\ConfigurationError;
use StrategyManagement\Adapters\Config\Environment;

/** Connection settings of the service's own database. */
final readonly class DatabaseSettings
{
    private const DEFAULT_PORT = '5432';

    private function __construct(
        private string $host,
        private int $port,
        private string $name,
        private string $user,
        private string $password,
    ) {
    }

    public static function fromEnvironment(Environment $environment): self
    {
        $port = $environment->optional('DATABASE_PORT', self::DEFAULT_PORT);
        if (1 !== preg_match('/^\d{1,5}$/D', $port)) {
            throw ConfigurationError::because('DATABASE_PORT must be a port number');
        }

        return new self(
            $environment->required('DATABASE_HOST'),
            (int) $port,
            $environment->required('DATABASE_NAME'),
            $environment->required('DATABASE_USER'),
            $environment->secret('DATABASE_PASSWORD'),
        );
    }

    /** @return array<string, mixed> the parameters of Doctrine DBAL */
    public function toConnectionParameters(): array
    {
        return [
            'driver' => 'pdo_pgsql',
            'host' => $this->host,
            'port' => $this->port,
            'dbname' => $this->name,
            'user' => $this->user,
            'password' => $this->password,
            'connect_timeout' => 3,
        ];
    }
}
