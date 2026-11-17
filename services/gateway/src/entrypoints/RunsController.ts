import { Body, Controller, Get, Inject, Param, Post, Res, UseGuards } from '@nestjs/common';
import type { Response } from 'express';
import { RunsProxy } from '../application/RunsProxy';
import { AccessGuard } from './AccessGuard';
import { RUNS_PROXY } from './tokens';
import { upstreamAnswer } from './UpstreamAnswer';

/** The run endpoints of gateway.openapi.yaml: translation only, proxied to strategy-management. */
@Controller('api/v1/runs')
@UseGuards(AccessGuard)
export class RunsController {
  constructor(@Inject(RUNS_PROXY) private readonly runs: RunsProxy) {}

  @Post()
  async start(@Body() body: unknown, @Res() response: Response): Promise<void> {
    upstreamAnswer.send(
      response,
      await this.runs.startRun(body, upstreamAnswer.correlationIdOf(response)),
    );
  }

  /** Declared before the `:runId` route, which would otherwise take "latest" for an id. */
  @Get('latest')
  async latest(@Res() response: Response): Promise<void> {
    upstreamAnswer.send(
      response,
      await this.runs.latestRun(upstreamAnswer.correlationIdOf(response)),
    );
  }

  @Get(':runId')
  async get(@Param('runId') runId: string, @Res() response: Response): Promise<void> {
    upstreamAnswer.send(
      response,
      await this.runs.getRun(runId, upstreamAnswer.correlationIdOf(response)),
    );
  }

  @Post(':runId/stop')
  async stop(@Param('runId') runId: string, @Res() response: Response): Promise<void> {
    upstreamAnswer.send(
      response,
      await this.runs.stopRun(runId, upstreamAnswer.correlationIdOf(response)),
    );
  }
}
