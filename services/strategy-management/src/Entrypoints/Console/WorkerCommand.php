<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Console;

use Psr\Log\LoggerInterface;
use StrategyManagement\Adapters\Metrics\PrometheusMetrics;
use StrategyManagement\Entrypoints\Worker\ProcessShutdownSignal;
use StrategyManagement\Entrypoints\Worker\WorkerHttpServer;
use StrategyManagement\Entrypoints\Worker\WorkerLoop;
use Symfony\Component\Console\Attribute\AsCommand;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Command\SignalableCommandInterface;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Output\OutputInterface;

/** The long-running worker: outbox relay, status consumer and start timeout loop, until SIGTERM. */
#[AsCommand(name: 'app:worker', description: 'Relay the outbox, consume executor statuses, expire starting runs')]
final class WorkerCommand extends Command implements SignalableCommandInterface
{
    public function __construct(
        private readonly WorkerLoop $loop,
        private readonly WorkerHttpServer $server,
        private readonly PrometheusMetrics $metrics,
        private readonly ProcessShutdownSignal $shutdown,
        private readonly LoggerInterface $logger,
    ) {
        parent::__construct();
    }

    /** @return list<int> */
    public function getSubscribedSignals(): array
    {
        return [SIGTERM, SIGINT];
    }

    public function handleSignal(int $signal, int|false $previousExitCode = 0): int|false
    {
        $this->shutdown->request();

        return false;
    }

    protected function execute(InputInterface $input, OutputInterface $output): int
    {
        $this->server->listen();
        $this->metrics->announceWorker();
        $this->logger->info('worker started', ['listen' => $this->server->boundAddress()]);
        try {
            $this->loop->run();
        } finally {
            $this->server->close();
        }
        $this->logger->info('worker stopped');

        return Command::SUCCESS;
    }
}
