<?php

declare(strict_types=1);

namespace StrategyOutcomes\Tests\Support;

use Prometheus\CollectorRegistry;
use Prometheus\Storage\InMemory;
use Psr\Log\NullLogger;
use StrategyOutcomes\Adapters\Logging\CorrelationContext;
use StrategyOutcomes\Adapters\Metrics\PrometheusMetrics;
use StrategyOutcomes\Adapters\Metrics\RuntimeMetrics;
use StrategyOutcomes\Application\ListRunEvents;
use StrategyOutcomes\Application\ReadinessCheck;
use StrategyOutcomes\Entrypoints\Http\CorrelationIds;
use StrategyOutcomes\Entrypoints\Http\EventPagePresenter;
use StrategyOutcomes\Entrypoints\Http\OperationsController;
use StrategyOutcomes\Entrypoints\Http\ProblemResponseSubscriber;
use StrategyOutcomes\Entrypoints\Http\RequestLifecycleSubscriber;
use StrategyOutcomes\Entrypoints\Http\RunEventsController;
use StrategyOutcomes\Entrypoints\OperationalEndpoints;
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

/** The HTTP layer of the service, wired like the kernel does, around a repository and readiness checks of the test. */
final class HttpHarness
{
    private readonly HttpKernel $kernel;
    public readonly PrometheusMetrics $metrics;
    public readonly RecordingLogger $logger;

    /** @param list<ReadinessCheck> $readiness */
    public function __construct(InMemoryEventRepository $repository, array $readiness = [], ?FixedClock $clock = null)
    {
        $this->logger = new RecordingLogger();
        $this->metrics = new PrometheusMetrics(new CollectorRegistry(new InMemory(), false), new RuntimeMetrics());
        $routes = new RouteCollection();
        $routes->add('list_run_events', new Route('/api/v1/runs/{run_id}/events', ['_controller' => new RunEventsController(new ListRunEvents($repository), new EventPagePresenter())], [], [], '', [], ['GET']));
        $operations = new OperationsController(new OperationalEndpoints($readiness, $this->metrics));
        foreach (['health_live' => '/health/live', 'health_ready' => '/health/ready', 'metrics' => '/metrics'] as $name => $path) {
            $routes->add($name, new Route($path, ['_controller' => $operations], [], [], '', [], ['GET']));
        }
        $router = new Router(new ClosureLoader(), static fn (): RouteCollection => $routes);

        $requests = new RequestStack();
        $dispatcher = new EventDispatcher();
        $dispatcher->addSubscriber(new RouterListener($router, $requests));
        $dispatcher->addSubscriber(new RequestLifecycleSubscriber(new CorrelationIds(), new CorrelationContext(), $this->metrics, $clock ?? new FixedClock(), $router, $this->logger));
        $dispatcher->addSubscriber(new ProblemResponseSubscriber(new NullLogger()));
        $this->kernel = new HttpKernel($dispatcher, new ControllerResolver(), $requests, new ArgumentResolver());
    }

    /** @param array<string, string> $headers */
    public function get(string $uri, array $headers = []): Response
    {
        $request = Request::create($uri, 'GET');
        foreach ($headers as $name => $value) {
            $request->headers->set($name, $value);
        }

        return $this->kernel->handle($request);
    }

    public function post(string $uri): Response
    {
        return $this->kernel->handle(Request::create($uri, 'POST'));
    }
}
