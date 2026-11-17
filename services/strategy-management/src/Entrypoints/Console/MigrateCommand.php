<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Console;

use Doctrine\DBAL\Exception as DbalException;
use Psr\Log\LoggerInterface;
use StrategyManagement\Adapters\Persistence\MigrationRunner;
use Symfony\Component\Console\Attribute\AsCommand;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Output\OutputInterface;

/** Applies the pending migrations; waits for the database to accept connections first. */
#[AsCommand(name: 'app:migrate', description: 'Apply the pending database migrations')]
final class MigrateCommand extends Command
{
    private const CONNECT_ATTEMPTS = 30;
    private const CONNECT_PAUSE_SECONDS = 2;

    public function __construct(private readonly MigrationRunner $migrations, private readonly LoggerInterface $logger)
    {
        parent::__construct();
    }

    protected function execute(InputInterface $input, OutputInterface $output): int
    {
        for ($attempt = 1;; ++$attempt) {
            try {
                $applied = $this->migrations->migrate();
                break;
            } catch (DbalException $error) {
                if ($attempt >= self::CONNECT_ATTEMPTS) {
                    $this->logger->error('migrations failed', ['reason' => $error->getMessage()]);

                    return Command::FAILURE;
                }
                $this->logger->warning('database not ready for migrations, retrying', ['attempt' => $attempt, 'reason' => $error->getMessage()]);
                sleep(self::CONNECT_PAUSE_SECONDS);
            }
        }
        $this->logger->info('migrations checked', ['applied' => $applied]);

        return Command::SUCCESS;
    }
}
