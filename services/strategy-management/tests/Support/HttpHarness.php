<?php

declare(strict_types=1);

namespace StrategyManagement\Tests\Support;

use Prometheus\CollectorRegistry;
use Prometheus\Storage\InMemory;
use Psr\Log\NullLogger;
use StrategyManagement\Adapters\Logging\CorrelationContext;
use StrategyManagement\Adapters\Metrics\PrometheusMetrics;
use StrategyManagement\Adapters\Metrics\RuntimeMetrics;
use StrategyManagement\Application\GetLatestRun;
use StrategyManagement\Application\GetRun;
use StrategyManagement\Application\ReadinessCheck;
use StrategyManagement\Application\RunDefaults;
use StrategyManagement\Application\RunMessages;
use StrategyManagement\Application\RunOutbox;
use StrategyManagement\Application\StartRun;
use StrategyManagement\Application\StopRun;
use StrategyManagement\Domain\Instrument;
use StrategyManagement\Domain\StrategyId;
use StrategyManagement\Domain\Timeframe;
use StrategyManagement\Entrypoints\Http\CorrelationIds;
use StrategyManagement\Entrypoints\Http\OperationsController;
use StrategyManagement\Entrypoints\Http\ProblemResponseSubscriber;
use StrategyManagement\Entrypoints\Http\RequestLifecycleSubscriber;
use StrategyManagement\Entrypoints\Http\RunsController;
use StrategyManagement\Entrypoints\OperationalEndpoints;
use Symfony\Component\EventDispatcher\EventDispatcher;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\RequestStack;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Controller\ArgumentResolver;
use Symfony\Component\HttpKernel\Controller\ControllerResolver;
use Symfony\Component\HttpKernel\EventListener\RouterListener;
use Symfony\Component\HttpKernel\HttpKernel;
use Symfony\Component\Routing\Loader\ClosureLoader;
use Symfony\Component\Routing\Route;
use Symfony\Component\Routing\RouteCollection;
use Symfony\Component\Routing\Router;

/** The HTTP layer of the service, wired like the kernel does, around in-memory ports and readiness checks of the test. */
final class HttpHarness
{
    public readonly InMemoryDatabase $database;
    public readonly InMemoryOutbox $outbox;
    public readonly PrometheusMetrics $metrics;
    public readonly FixedClock $clock;
    public readonly RecordingLogger $logger;
    private readonly HttpKernel $kernel;

    /** @param list<ReadinessCheck> $readiness */
    public function __construct(array $readiness = [], ?FixedClock $clock = null)
    {
        $this->clock = $clock ?? new FixedClock();
        $this->logger = new RecordingLogger();
        $this->database = new InMemoryDatabase();
        $this->outbox = new InMemoryOutbox($this->database);
        $this->metrics = new PrometheusMetrics(new CollectorRegistry(new InMemory(), false), new RuntimeMetrics());

        $runs = new InMemoryRunRepository($this->database);
        $transactions = new InMemoryTransactions($this->database);
        $runOutbox = new RunOutbox($this->outbox, new RunMessages($this->clock, new SequentialIds()), $this->metrics, $this->logger);
        $defaults = new RunDefaults(StrategyId::fromString('every-fifth-candle'), Timeframe::M5, [Instrument::fromString('EURUSD')]);
        $controller = new RunsController(
            new StartRun($runs, $runOutbox, $transactions, $defaults, $this->clock, new SequentialIds(), $this->metrics),
            new StopRun($runs, $runOutbox, $transactions, $this->clock),
            new GetRun($runs),
            new GetLatestRun($runs),
        );

        $routes = new RouteCollection();
        $routes->add('start_run', new Route('/api/v1/runs', ['_controller' => [$controller, 'start']], [], [], '', [], ['POST']));
        $routes->add('get_latest_run', new Route('/api/v1/runs/latest', ['_controller' => [$controller, 'latest']], [], [], '', [], ['GET']));
        $routes->add('get_run', new Route('/api/v1/runs/{run_id}', ['_controller' => [$controller, 'get']], [], [], '', [], ['GET']));
        $routes->add('stop_run', new Route('/api/v1/runs/{run_id}/stop', ['_controller' => [$controller, 'stop']], [], [], '', [], ['POST']));
        $operations = new OperationsController(new OperationalEndpoints($readiness, $this->metrics));
        foreach (['health_live' => '/health/live', 'health_ready' => '/health/ready', 'metrics' => '/metrics'] as $name => $path) {
            $routes->add($name, new Route($path, ['_controller' => $operations], [], [], '', [], ['GET']));
        }
        $router = new Router(new ClosureLoader(), static fn (): RouteCollection => $routes);

        $requests = new RequestStack();
        $dispatcher = new EventDispatcher();
        $dispatcher->addSubscriber(new RouterListener($router, $requests));
        $dispatcher->addSubscriber(new RequestLifecycleSubscriber(new CorrelationIds(), new CorrelationContext(), $this->metrics, $this->clock, $router, $this->logger));
        $dispatcher->addSubscriber(new ProblemResponseSubscriber(new NullLogger()));
        $this->kernel = new HttpKernel($dispatcher, new ControllerResolver(), $requests, new ArgumentResolver());
    }

    /** @param array<string, string> $headers */
    public function get(string $uri, array $headers = []): Response
    {
        return $this->send(Request::create($uri, 'GET'), $headers);
    }

    /** @param array<string, string> $headers */
    public function post(string $uri, string $body = '', array $headers = []): Response
    {
        return $this->send(Request::create($uri, 'POST', content: $body), $headers);
    }

    /** @param array<string, string> $headers */
    private function send(Request $request, array $headers): Response
    {
        foreach ($headers as $name => $value) {
            $request->headers->set($name, $value);
        }

        return $this->kernel->handle($request);
    }
}
