<?php

declare(strict_types=1);

namespace StrategyOutcomes\Entrypoints\Http;

use Psr\Log\LoggerInterface;
use StrategyOutcomes\Application\EventStoreUnavailable;
use StrategyOutcomes\Application\InvalidPageRequest;
use Symfony\Component\EventDispatcher\EventSubscriberInterface;
use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\HttpKernel\Event\ExceptionEvent;
use Symfony\Component\HttpKernel\Exception\HttpExceptionInterface;
use Symfony\Component\HttpKernel\KernelEvents;

/** Turns every failure into an RFC 9457 problem body as defined by error.schema.json. */
final readonly class ProblemResponseSubscriber implements EventSubscriberInterface
{
    private const MEDIA_TYPE = 'application/problem+json';

    public function __construct(private LoggerInterface $logger)
    {
    }

    public static function getSubscribedEvents(): array
    {
        return [KernelEvents::EXCEPTION => 'onException'];
    }

    public function onException(ExceptionEvent $event): void
    {
        $error = $event->getThrowable();
        $correlationId = (string) $event->getRequest()->attributes->get(RequestLifecycleSubscriber::CORRELATION_ATTRIBUTE);

        if ($error instanceof InvalidPageRequest) {
            $problem = [400, 'VALIDATION_FAILED', 'Invalid request', false, $error->getMessage()];
        } elseif ($error instanceof HttpExceptionInterface) {
            $problem = [404, 'NOT_FOUND', 'Not found', false, 'No such resource.'];
        } elseif ($error instanceof EventStoreUnavailable) {
            $this->logger->error('request failed: the event store is unavailable', ['reason' => $error->getMessage()]);
            $problem = [500, 'INTERNAL_ERROR', 'Temporarily unavailable', true, 'The event store is not reachable, try again.'];
        } else {
            $this->logger->error('request failed', ['exception' => $error]);
            $problem = [500, 'INTERNAL_ERROR', 'Internal error', false, 'The request could not be processed.'];
        }
        [$status, $code, $title, $retryable, $detail] = $problem;

        $response = new JsonResponse([
            'type' => 'about:blank',
            'title' => $title,
            'status' => $status,
            'detail' => $detail,
            'code' => $code,
            'retryable' => $retryable,
            'correlation_id' => $correlationId,
        ], $status, ['Content-Type' => self::MEDIA_TYPE]);
        $event->setResponse($response);
    }
}
