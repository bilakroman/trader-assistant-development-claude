<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Http;

use StrategyManagement\Adapters\Logging\CorrelationContext;
use StrategyManagement\Adapters\Metrics\PrometheusMetrics;
use StrategyManagement\Application\Clock;
use Symfony\Component\EventDispatcher\EventSubscriberInterface;
use Symfony\Component\HttpKernel\Event\RequestEvent;
use Symfony\Component\HttpKernel\Event\ResponseEvent;
use Symfony\Component\HttpKernel\Event\TerminateEvent;
use Symfony\Component\HttpKernel\KernelEvents;
use Symfony\Component\Routing\RouterInterface;

/** Per request: the correlation id (accepted or generated, echoed in the response) and the HTTP metrics. */
final readonly class RequestLifecycleSubscriber implements EventSubscriberInterface
{
    public const CORRELATION_HEADER = 'X-Correlation-Id';
    public const CORRELATION_ATTRIBUTE = 'correlation_id';
    private const STARTED_ATTRIBUTE = 'request_started_at';
    private const UNMATCHED_ROUTE = 'unmatched';

    public function __construct(
        private CorrelationIds $correlationIds,
        private CorrelationContext $context,
        private PrometheusMetrics $metrics,
        private Clock $clock,
        private RouterInterface $router,
    ) {
    }

    public static function getSubscribedEvents(): array
    {
        return [
            KernelEvents::REQUEST => ['onRequest', 256],
            KernelEvents::RESPONSE => 'onResponse',
            KernelEvents::TERMINATE => 'onTerminate',
        ];
    }

    public function onRequest(RequestEvent $event): void
    {
        if (!$event->isMainRequest()) {
            return;
        }
        $request = $event->getRequest();
        $correlationId = $this->correlationIds->acceptOrGenerate($request->headers->get(self::CORRELATION_HEADER));
        $request->attributes->set(self::CORRELATION_ATTRIBUTE, $correlationId);
        $request->attributes->set(self::STARTED_ATTRIBUTE, (float) $this->clock->now()->format('U.u'));
        $this->context->begin($correlationId);
    }

    public function onResponse(ResponseEvent $event): void
    {
        if (!$event->isMainRequest()) {
            return;
        }
        $request = $event->getRequest();
        $response = $event->getResponse();
        $response->headers->set(self::CORRELATION_HEADER, (string) $request->attributes->get(self::CORRELATION_ATTRIBUTE));

        $started = $request->attributes->get(self::STARTED_ATTRIBUTE);
        $elapsed = is_float($started) ? (float) $this->clock->now()->format('U.u') - $started : 0.0;
        $this->metrics->observeRequest($request->getMethod(), $this->routeTemplate($request->attributes->get('_route')), $response->getStatusCode(), max(0.0, $elapsed));
    }

    public function onTerminate(TerminateEvent $event): void
    {
        $this->context->end();
    }

    private function routeTemplate(mixed $routeName): string
    {
        if (!is_string($routeName)) {
            return self::UNMATCHED_ROUTE;
        }

        return $this->router->getRouteCollection()->get($routeName)?->getPath() ?? self::UNMATCHED_ROUTE;
    }
}
