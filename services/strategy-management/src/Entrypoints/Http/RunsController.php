<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Http;

use StrategyManagement\Application\GetLatestRun;
use StrategyManagement\Application\GetRun;
use StrategyManagement\Application\RunRepresentation;
use StrategyManagement\Application\StartRun;
use StrategyManagement\Application\StopRun;
use StrategyManagement\Domain\RunSnapshot;
use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Attribute\AsController;
use Symfony\Component\Routing\Attribute\Route;

/** The run endpoints of strategy-management.openapi.yaml; translation only, the use cases decide. */
#[AsController]
final readonly class RunsController
{
    public function __construct(
        private StartRun $startRun,
        private StopRun $stopRun,
        private GetRun $getRun,
        private GetLatestRun $getLatestRun,
    ) {
    }

    #[Route('/api/v1/runs', name: 'start_run', methods: ['POST'])]
    public function start(Request $request): JsonResponse
    {
        $body = StartRunRequest::fromBody($request->getContent());

        return $this->present($this->startRun->execute($body->instrument()), Response::HTTP_ACCEPTED);
    }

    #[Route('/api/v1/runs/latest', name: 'get_latest_run', methods: ['GET'], priority: 10)]
    public function latest(): JsonResponse
    {
        $run = $this->getLatestRun->execute();

        return new JsonResponse(['run' => null === $run ? null : RunRepresentation::of($run)]);
    }

    #[Route('/api/v1/runs/{run_id}', name: 'get_run', methods: ['GET'])]
    public function get(string $run_id): JsonResponse
    {
        return $this->present($this->getRun->execute($run_id), Response::HTTP_OK);
    }

    #[Route('/api/v1/runs/{run_id}/stop', name: 'stop_run', methods: ['POST'])]
    public function stop(string $run_id): JsonResponse
    {
        return $this->present($this->stopRun->execute($run_id), Response::HTTP_ACCEPTED);
    }

    private function present(RunSnapshot $run, int $status): JsonResponse
    {
        return new JsonResponse(RunRepresentation::of($run), $status);
    }
}
