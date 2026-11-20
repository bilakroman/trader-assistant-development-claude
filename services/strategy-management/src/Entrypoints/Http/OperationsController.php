<?php

declare(strict_types=1);

namespace StrategyManagement\Entrypoints\Http;

use StrategyManagement\Entrypoints\OperationalEndpoints;
use Symfony\Component\DependencyInjection\Attribute\Autowire;
use Symfony\Component\HttpFoundation\Request;
use Symfony\Component\HttpFoundation\Response;
use Symfony\Component\HttpKernel\Attribute\AsController;
use Symfony\Component\HttpKernel\Exception\NotFoundHttpException;
use Symfony\Component\Routing\Attribute\Route;

/** Health and metrics of the HTTP container. */
#[AsController]
final readonly class OperationsController
{
    public function __construct(#[Autowire(service: 'endpoints.http')] private OperationalEndpoints $endpoints)
    {
    }

    #[Route(OperationalEndpoints::LIVE, name: 'health_live', methods: ['GET'])]
    #[Route(OperationalEndpoints::READY, name: 'health_ready', methods: ['GET'])]
    #[Route(OperationalEndpoints::METRICS, name: 'metrics', methods: ['GET'])]
    public function __invoke(Request $request): Response
    {
        $endpoint = $this->endpoints->respond($request->getPathInfo()) ?? throw new NotFoundHttpException();

        return new Response($endpoint->body(), $endpoint->status(), ['Content-Type' => $endpoint->contentType()]);
    }
}
