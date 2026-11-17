<?php

declare(strict_types=1);

namespace StrategyOutcomes\Entrypoints\Http;

use StrategyOutcomes\Application\ListRunEvents;
use StrategyOutcomes\Application\ListRunEventsQuery;
use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpKernel\Attribute\AsController;
use Symfony\Component\Routing\Attribute\Route;

/** GET /api/v1/runs/{run_id}/events of strategy-outcomes.openapi.yaml. */
#[AsController]
final readonly class RunEventsController
{
    public function __construct(private ListRunEvents $listRunEvents, private EventPagePresenter $presenter)
    {
    }

    #[Route('/api/v1/runs/{run_id}/events', name: 'list_run_events', methods: ['GET'])]
    public function __invoke(Request $request, string $run_id): JsonResponse
    {
        $query = ListRunEventsQuery::fromRequestValues(
            $run_id,
            $this->queryValue($request, 'after_sequence'),
            $this->queryValue($request, 'limit'),
        );

        return $this->presenter->present($this->listRunEvents->execute($query));
    }

    private function queryValue(Request $request, string $name): ?string
    {
        $value = $request->query->all()[$name] ?? null;

        return is_string($value) ? $value : (null === $value ? null : '');
    }
}
