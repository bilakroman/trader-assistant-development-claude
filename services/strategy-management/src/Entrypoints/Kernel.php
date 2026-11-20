<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints;

use Doctrine\DBAL\Connection;
use Prometheus\CollectorRegistry;
use Psr\Log\LoggerInterface;
use StrategyManagement\Adapters\Amqp\AmqpChannelProvider;
use StrategyManagement\Adapters\Amqp\AmqpCommandPublisher;
use StrategyManagement\Adapters\Amqp\AmqpReadiness;
use StrategyManagement\Adapters\Amqp\AmqpSettings;
use StrategyManagement\Adapters\Amqp\AmqpStatusQueue;
use StrategyManagement\Adapters\Config\Environment;
use StrategyManagement\Adapters\Config\RunSettings;
use StrategyManagement\Adapters\Kafka\KafkaSettings;
use StrategyManagement\Adapters\Kafka\RdKafkaRunStatePublisher;
use StrategyManagement\Adapters\Logging\CorrelationContext;
use StrategyManagement\Adapters\Logging\LoggerFactory;
use StrategyManagement\Adapters\Metrics\MetricsRegistryFactory;
use StrategyManagement\Adapters\Metrics\PrometheusMetrics;
use StrategyManagement\Adapters\Metrics\RuntimeMetrics;
use StrategyManagement\Adapters\Persistence\ConnectionFactory;
use StrategyManagement\Adapters\Persistence\Database;
use StrategyManagement\Adapters\Persistence\DatabaseReadiness;
use StrategyManagement\Adapters\Persistence\DatabaseSettings;
use StrategyManagement\Adapters\Persistence\DbalOutbox;
use StrategyManagement\Adapters\Persistence\DbalRunRepository;
use StrategyManagement\Adapters\Persistence\DbalTransactionManager;
use StrategyManagement\Adapters\Persistence\MigrationFiles;
use StrategyManagement\Adapters\Persistence\MigrationRunner;
use StrategyManagement\Adapters\Persistence\UuidIdGenerator;
use StrategyManagement\Adapters\Time\SystemClock;
use StrategyManagement\Application\ApplyExecutorStatus;
use StrategyManagement\Application\Clock;
use StrategyManagement\Application\CommandPublisher;
use StrategyManagement\Application\ConfiguredStrategyReadiness;
use StrategyManagement\Application\ConsumeExecutorStatuses;
use StrategyManagement\Application\ExecutorMessageParser;
use StrategyManagement\Application\ExpireStartingRuns;
use StrategyManagement\Application\GetLatestRun;
use StrategyManagement\Application\GetRun;
use StrategyManagement\Application\HandleExecutorStarted;
use StrategyManagement\Application\IdGenerator;
use StrategyManagement\Application\KnownStrategies;
use StrategyManagement\Application\Outbox;
use StrategyManagement\Application\OutboxStore;
use StrategyManagement\Application\RelayOutbox;
use StrategyManagement\Application\RetryBackoff;
use StrategyManagement\Application\RunDefaults;
use StrategyManagement\Application\RunMessages;
use StrategyManagement\Application\RunMetrics;
use StrategyManagement\Application\RunOutbox;
use StrategyManagement\Application\RunRepository;
use StrategyManagement\Application\RunStatePublisher;
use StrategyManagement\Application\ShutdownSignal;
use StrategyManagement\Application\StartRun;
use StrategyManagement\Application\StartTimeout;
use StrategyManagement\Application\StatusQueue;
use StrategyManagement\Application\StopRun;
use StrategyManagement\Application\TransactionManager;
use StrategyManagement\Entrypoints\Console\MigrateCommand;
use StrategyManagement\Entrypoints\Console\WorkerCommand;
use StrategyManagement\Entrypoints\Http\CorrelationIds;
use StrategyManagement\Entrypoints\Http\OperationsController;
use StrategyManagement\Entrypoints\Http\ProblemResponseSubscriber;
use StrategyManagement\Entrypoints\Http\RequestLifecycleSubscriber;
use StrategyManagement\Entrypoints\Http\RunsController;
use StrategyManagement\Entrypoints\Worker\ProcessShutdownSignal;
use StrategyManagement\Entrypoints\Worker\WorkerHttpServer;
use StrategyManagement\Entrypoints\Worker\WorkerLoop;
use Symfony\Bundle\FrameworkBundle\FrameworkBundle;
use Symfony\Bundle\FrameworkBundle\Kernel\MicroKernelTrait;
use Symfony\Component\DependencyInjection\Loader\Configurator\ContainerConfigurator;
use Symfony\Component\DependencyInjection\Loader\Configurator\ServicesConfigurator;
use Symfony\Component\HttpKernel\Kernel as HttpKernel;
use Symfony\Component\Routing\Loader\Configurator\RoutingConfigurator;

use function Symfony\Component\DependencyInjection\Loader\Configurator\service;

/** Composition root: wires the layers for both containers (`http` and `worker`) of the one image. */
final class Kernel extends HttpKernel
{
    use MicroKernelTrait;

    public function registerBundles(): iterable
    {
        yield new FrameworkBundle();
    }

    public function getProjectDir(): string
    {
        return dirname(__DIR__, 2);
    }

    public function getLogDir(): string
    {
        return sys_get_temp_dir();
    }

    private function configureRoutes(RoutingConfigurator $routes): void
    {
        $routes->import($this->getProjectDir().'/src/Entrypoints/Http/', 'attribute');
    }

    private function configureContainer(ContainerConfigurator $container): void
    {
        $container->extension('framework', [
            'http_method_override' => false,
            'handle_all_throwables' => true,
            'php_errors' => ['log' => true],
            'router' => ['utf8' => true],
        ]);

        $services = $container->services();
        $services->defaults()->autowire()->autoconfigure();
        $this->configureInfrastructure($services);
        $this->configureApplication($services);
        $this->configureEntrypoints($services);
    }

    private function configureInfrastructure(ServicesConfigurator $services): void
    {
        $services->set(Environment::class)->factory([Environment::class, 'fromProcess']);
        $services->set(CorrelationContext::class);
        $services->set('app.logger', LoggerInterface::class)->factory([LoggerFactory::class, 'create'])
            ->args([service(Environment::class), service(CorrelationContext::class)]);
        $services->alias(LoggerInterface::class, 'app.logger');
        $services->set('logger', LoggerInterface::class)->factory([LoggerFactory::class, 'createForFramework'])
            ->args([service(Environment::class), service(CorrelationContext::class)]);

        $services->set(DatabaseSettings::class)->factory([DatabaseSettings::class, 'fromEnvironment'])->args([service(Environment::class)]);
        $services->set(Connection::class)->factory([ConnectionFactory::class, 'create'])->args([service(DatabaseSettings::class)]);
        $services->set(Database::class);
        $services->set(MigrationFiles::class)->args([$this->getProjectDir().'/migrations']);
        $services->set(MigrationRunner::class);
        $services->set(DatabaseReadiness::class);
        $services->set(RunRepository::class, DbalRunRepository::class);
        $services->set(DbalOutbox::class);
        $services->alias(Outbox::class, DbalOutbox::class);
        $services->alias(OutboxStore::class, DbalOutbox::class);
        $services->set(TransactionManager::class, DbalTransactionManager::class);
        $services->set(IdGenerator::class, UuidIdGenerator::class);

        $services->set(AmqpSettings::class)->factory([AmqpSettings::class, 'fromEnvironment'])->args([service(Environment::class)]);
        $services->set(AmqpChannelProvider::class);
        $services->set(AmqpReadiness::class);
        $services->set(CommandPublisher::class, AmqpCommandPublisher::class);
        $services->set(StatusQueue::class, AmqpStatusQueue::class);

        $services->set(KafkaSettings::class)->factory([KafkaSettings::class, 'fromEnvironment'])->args([service(Environment::class)]);
        $services->set(RdKafkaRunStatePublisher::class);
        $services->alias(RunStatePublisher::class, RdKafkaRunStatePublisher::class);

        $services->set(CollectorRegistry::class)->factory([MetricsRegistryFactory::class, 'create'])->args([service(Environment::class)]);
        $services->set(RuntimeMetrics::class);
        $services->set(PrometheusMetrics::class);
        $services->alias(RunMetrics::class, PrometheusMetrics::class);
        $services->set(Clock::class, SystemClock::class);
    }

    private function configureApplication(ServicesConfigurator $services): void
    {
        $services->set(RunDefaults::class)->factory([RunSettings::class, 'defaults'])->args([service(Environment::class)]);
        $services->set(KnownStrategies::class)->factory([RunSettings::class, 'knownStrategies'])->args([service(Environment::class)]);
        $services->set(ConfiguredStrategyReadiness::class);
        $services->set(RunMessages::class);
        $services->set(RunOutbox::class);
        $services->set(StartRun::class);
        $services->set(StopRun::class);
        $services->set(GetRun::class);
        $services->set(GetLatestRun::class);
        $services->set(ApplyExecutorStatus::class);
        $services->set(HandleExecutorStarted::class);
        $services->set(StartTimeout::class)->factory([RunSettings::class, 'startTimeout'])->args([service(Environment::class)]);
        $services->set(ExpireStartingRuns::class);
        $services->set(ExecutorMessageParser::class);
        $services->set(RetryBackoff::class);
        $services->set(RelayOutbox::class);
        $services->set(ConsumeExecutorStatuses::class);
    }

    private function configureEntrypoints(ServicesConfigurator $services): void
    {
        $services->set('endpoints.http', OperationalEndpoints::class)
            ->args([[service(DatabaseReadiness::class), service(ConfiguredStrategyReadiness::class)], service(PrometheusMetrics::class)]);
        $services->set('endpoints.worker', OperationalEndpoints::class)
            ->args([[service(DatabaseReadiness::class), service(ConfiguredStrategyReadiness::class), service(AmqpReadiness::class), service(RdKafkaRunStatePublisher::class)], service(PrometheusMetrics::class)]);

        $services->set(CorrelationIds::class);
        $services->set(RunsController::class);
        $services->set(OperationsController::class);
        $services->set(RequestLifecycleSubscriber::class);
        $services->set(ProblemResponseSubscriber::class);

        $services->set(WorkerHttpServer::class)->factory([WorkerHttpServer::class, 'fromEnvironment'])
            ->args([service(Environment::class), service('endpoints.worker'), service(PrometheusMetrics::class), service(Clock::class), service('app.logger')]);
        $services->set(ProcessShutdownSignal::class);
        $services->alias(ShutdownSignal::class, ProcessShutdownSignal::class);
        $services->set(WorkerLoop::class);
        $services->set(MigrateCommand::class);
        $services->set(WorkerCommand::class);
    }
}
