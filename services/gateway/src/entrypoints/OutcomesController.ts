import { Controller, Get, Inject, Param, Req, Res, UseGuards } from '@nestjs/common';
import type { Request, Response } from 'express';
import { OutcomesProxy } from '../application/OutcomesProxy';
import { AccessGuard } from './AccessGuard';
import { OUTCOMES_PROXY } from './tokens';
import { upstreamAnswer } from './UpstreamAnswer';

/** GET /api/v1/runs/{run_id}/events: translation only, proxied to strategy-outcomes. */
@Controller('api/v1/runs/:runId/events')
@UseGuards(AccessGuard)
export class OutcomesController {
  constructor(@Inject(OUTCOMES_PROXY) private readonly outcomes: OutcomesProxy) {}

  @Get()
  async list(
    @Param('runId') runId: string,
    @Req() request: Request,
    @Res() response: Response,
  ): Promise<void> {
    upstreamAnswer.send(
      response,
      await this.outcomes.listRunEvents(
        runId,
        request.query,
        upstreamAnswer.correlationIdOf(response),
      ),
    );
  }
}
