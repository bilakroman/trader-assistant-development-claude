<?php

declare(strict_types=1);

namespace StrategyOutcomes\Entrypoints\Console;

use Psr\Log\LoggerInterface;
use StrategyOutcomes\Adapters\Metrics\PrometheusMetrics;
use StrategyOutcomes\Application\ConsumeStrategyEvents;
use StrategyOutcomes\Application\EventStream;
use StrategyOutcomes\Application\StreamFailure;
use StrategyOutcomes\Entrypoints\Worker\ProcessShutdownSignal;
use StrategyOutcomes\Entrypoints\Worker\WorkerHttpServer;
use Symfony\Component\Console\Attribute\AsCommand;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Command\SignalableCommandInterface;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Output\OutputInterface;

/** The long-running worker: consumes strategy events until SIGTERM, then leaves the consumer group. */
#[AsCommand(name: 'app:worker', description: 'Consume strategy events and store them')]
final class WorkerCommand extends Command implements SignalableCommandInterface
{
    public function __construct(
        private readonly ConsumeStrategyEvents $consume,
        private readonly EventStream $stream,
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
        $this->metrics->announceConsumer();
        $this->logger->info('worker started', ['listen' => $this->server->boundAddress()]);
        try {
            $this->consume->run();
        } catch (StreamFailure $error) {
            $this->logger->error('the event stream failed, the worker stops', ['reason' => $error->getMessage()]);

            return Command::FAILURE;
        } finally {
            $this->stream->close();
            $this->server->close();
        }
        $this->logger->info('worker stopped');

        return Command::SUCCESS;
    }
}
