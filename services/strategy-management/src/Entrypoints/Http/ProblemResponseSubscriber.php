<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Http;

use Psr\Log\LoggerInterface;
use StrategyManagement\Application\RunAlreadyActive;
use StrategyManagement\Application\RunNotFound;
use StrategyManagement\Application\RunStoreUnavailable;
use StrategyManagement\Application\UnknownInstrument;
use StrategyManagement\Domain\InvalidRunValue;
use Symfony\Component\EventDispatcher\EventSubscriberInterface;
use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\HttpKernel\Event\ExceptionEvent;
use Symfony\Component\HttpKernel\Exception\HttpExceptionInterface;
use Symfony\Component\HttpKernel\KernelEvents;
use Throwable;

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
        [$status, $code, $title, $retryable, $detail] = $this->describe($error);

        $event->setResponse(new JsonResponse([
            'type' => 'about:blank',
            'title' => $title,
            'status' => $status,
            'detail' => $detail,
            'code' => $code,
            'retryable' => $retryable,
            'correlation_id' => $correlationId,
        ], $status, ['Content-Type' => self::MEDIA_TYPE]));
    }

    /** @return array{int, string, string, bool, string} status, code, title, retryable, detail */
    private function describe(Throwable $error): array
    {
        if ($error instanceof InvalidRequestBody || $error instanceof InvalidRunValue) {
            return [400, 'VALIDATION_FAILED', 'Invalid request', false, $error->getMessage()];
        }
        if ($error instanceof RunNotFound) {
            return [404, 'NOT_FOUND', 'Not found', false, 'No such run.'];
        }
        if ($error instanceof UnknownInstrument) {
            return [404, 'NOT_FOUND', 'Not found', false, 'The instrument is not served.'];
        }
        if ($error instanceof RunAlreadyActive) {
            return [409, 'CONFLICT', 'Conflict', false, 'A run is already active. Stop it before starting another.'];
        }
        if ($error instanceof HttpExceptionInterface) {
            return [404, 'NOT_FOUND', 'Not found', false, 'No such resource.'];
        }
        if ($error instanceof RunStoreUnavailable) {
            $this->logger->error('request failed: the run store is unavailable', ['reason' => $error->getMessage()]);

            return [500, 'INTERNAL_ERROR', 'Temporarily unavailable', true, 'The run store is not reachable, try again.'];
        }
        $this->logger->error('request failed', ['exception' => $error]);

        return [500, 'INTERNAL_ERROR', 'Internal error', false, 'The request could not be processed.'];
    }
}
