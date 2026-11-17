<?php

declare(strict_types=1);

namespace StrategyOutcomes\Entrypoints;

use Doctrine\DBAL\Connection;
use Prometheus\CollectorRegistry;
use Psr\Log\LoggerInterface;
use StrategyOutcomes\Adapters\Config\Environment;
use StrategyOutcomes\Adapters\Kafka\EventStreamReadiness;
use StrategyOutcomes\Adapters\Kafka\KafkaSettings;
use StrategyOutcomes\Adapters\Kafka\RdKafkaEventStream;
use StrategyOutcomes\Adapters\Logging\CorrelationContext;
use StrategyOutcomes\Adapters\Logging\LoggerFactory;
use StrategyOutcomes\Adapters\Metrics\MetricsRegistryFactory;
use StrategyOutcomes\Adapters\Metrics\PrometheusMetrics;
use StrategyOutcomes\Adapters\Metrics\RuntimeMetrics;
use StrategyOutcomes\Adapters\Persistence\ConnectionFactory;
use StrategyOutcomes\Adapters\Persistence\DatabaseReadiness;
use StrategyOutcomes\Adapters\Persistence\DatabaseSettings;
use StrategyOutcomes\Adapters\Persistence\DbalEventRepository;
use StrategyOutcomes\Adapters\Persistence\MigrationFiles;
use StrategyOutcomes\Adapters\Persistence\MigrationRunner;
use StrategyOutcomes\Adapters\Time\SystemClock;
use StrategyOutcomes\Application\Clock;
use StrategyOutcomes\Application\ConsumerMetrics;
use StrategyOutcomes\Application\ConsumeStrategyEvents;
use StrategyOutcomes\Application\EventRepository;
use StrategyOutcomes\Application\EventStream;
use StrategyOutcomes\Application\Heartbeat;
use StrategyOutcomes\Application\ListRunEvents;
use StrategyOutcomes\Application\Pauser;
use StrategyOutcomes\Application\RetryBackoff;
use StrategyOutcomes\Application\ShutdownSignal;
use StrategyOutcomes\Application\StoreEvent;
use StrategyOutcomes\Application\StrategyEventMessageParser;
use StrategyOutcomes\Entrypoints\Console\MigrateCommand;
use StrategyOutcomes\Entrypoints\Console\WorkerCommand;
use StrategyOutcomes\Entrypoints\Http\CorrelationIds;
use StrategyOutcomes\Entrypoints\Http\EventPagePresenter;
use StrategyOutcomes\Entrypoints\Http\OperationsController;
use StrategyOutcomes\Entrypoints\Http\ProblemResponseSubscriber;
use StrategyOutcomes\Entrypoints\Http\RequestLifecycleSubscriber;
use StrategyOutcomes\Entrypoints\Http\RunEventsController;
use StrategyOutcomes\Entrypoints\Worker\ProcessShutdownSignal;
use StrategyOutcomes\Entrypoints\Worker\ServingPauser;
use StrategyOutcomes\Entrypoints\Worker\WorkerHeartbeat;
use StrategyOutcomes\Entrypoints\Worker\WorkerHttpServer;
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
        $services->set(MigrationFiles::class)->args([$this->getProjectDir().'/migrations']);
        $services->set(MigrationRunner::class);
        $services->set(DatabaseReadiness::class);
        $services->set(EventRepository::class, DbalEventRepository::class);

        $services->set(KafkaSettings::class)->factory([KafkaSettings::class, 'fromEnvironment'])->args([service(Environment::class)]);
        $services->set(EventStream::class, RdKafkaEventStream::class);
        $services->set(EventStreamReadiness::class);

        $services->set(CollectorRegistry::class)->factory([MetricsRegistryFactory::class, 'create'])->args([service(Environment::class)]);
        $services->set(RuntimeMetrics::class);
        $services->set(PrometheusMetrics::class);
        $services->alias(ConsumerMetrics::class, PrometheusMetrics::class);
        $services->set(Clock::class, SystemClock::class);
    }

    private function configureApplication(ServicesConfigurator $services): void
    {
        $services->set(StoreEvent::class);
        $services->set(ListRunEvents::class);
        $services->set(StrategyEventMessageParser::class);
        $services->set(RetryBackoff::class);
        $services->set(ConsumeStrategyEvents::class);
    }

    private function configureEntrypoints(ServicesConfigurator $services): void
    {
        $services->set('endpoints.http', OperationalEndpoints::class)
            ->args([[service(DatabaseReadiness::class)], service(PrometheusMetrics::class)]);
        $services->set('endpoints.worker', OperationalEndpoints::class)
            ->args([[service(DatabaseReadiness::class), service(EventStreamReadiness::class)], service(PrometheusMetrics::class)]);

        $services->set(CorrelationIds::class);
        $services->set(EventPagePresenter::class);
        $services->set(RunEventsController::class);
        $services->set(OperationsController::class);
        $services->set(RequestLifecycleSubscriber::class);
        $services->set(ProblemResponseSubscriber::class);

        $services->set(WorkerHttpServer::class)->factory([WorkerHttpServer::class, 'fromEnvironment'])
            ->args([service(Environment::class), service('endpoints.worker'), service(PrometheusMetrics::class), service(Clock::class), service('app.logger')]);
        $services->set(ProcessShutdownSignal::class);
        $services->alias(ShutdownSignal::class, ProcessShutdownSignal::class);
        $services->set(WorkerHeartbeat::class);
        $services->alias(Heartbeat::class, WorkerHeartbeat::class);
        $services->set(ServingPauser::class);
        $services->alias(Pauser::class, ServingPauser::class);
        $services->set(MigrateCommand::class);
        $services->set(WorkerCommand::class);
    }
}
