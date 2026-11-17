<?php

declare(strict_types=1);

namespace StrategyOutcomes\Entrypoints\Http;

use StrategyOutcomes\Domain\EventPage;
use StrategyOutcomes\Domain\StrategyEvent;
use Symfony\Component\HttpFoundation\JsonResponse;

/** Writes an event page in the shape of `EventPage` in strategy-outcomes.openapi.yaml. */
final class EventPagePresenter
{
    private const JSON_OPTIONS = JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION;

    public function present(EventPage $page): JsonResponse
    {
        $response = new JsonResponse([
            'items' => array_map($this->event(...), $page->events()),
            'next_after_sequence' => $page->nextAfterSequence()?->toInt(),
        ]);
        $response->setEncodingOptions(self::JSON_OPTIONS);

        return $response;
    }

    /** @return array<string, mixed> */
    private function event(StrategyEvent $event): array
    {
        $body = [
            'event_id' => $event->eventId()->toString(),
            'run_id' => $event->runId()->toString(),
            'strategy_id' => $event->strategyId()->toString(),
            'sequence' => $event->sequence()->toInt(),
            'event_time' => $event->eventTime()->toString(),
            'type' => $event->type()->value,
            'content' => ['text' => $event->text()->toString()],
        ];
        $details = $event->details();
        if (null !== $details) {
            $body['details'] = $details->toObject();
        }

        return $body;
    }
}
