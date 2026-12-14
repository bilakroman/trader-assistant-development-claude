import { Controller, Get, Inject, Post, Res, UseGuards } from '@nestjs/common';
import type { Response } from 'express';
import { GetMarketSource } from '../application/GetMarketSource';
import { ReplayProxy } from '../application/ReplayProxy';
import { AccessGuard } from './AccessGuard';
import { GET_MARKET_SOURCE, REPLAY_PROXY } from './tokens';
import { upstreamAnswer } from './UpstreamAnswer';

/** The source endpoints of gateway.openapi.yaml: translation only, proxied to market-data. */
@Controller('api/v1/source')
@UseGuards(AccessGuard)
export class SourceController {
  constructor(
    @Inject(GET_MARKET_SOURCE) private readonly getSource: GetMarketSource,
    @Inject(REPLAY_PROXY) private readonly replay: ReplayProxy,
  ) {}

  @Get()
  async show(@Res() response: Response): Promise<void> {
    upstreamAnswer.send(
      response,
      await this.getSource.execute(upstreamAnswer.correlationIdOf(response)),
    );
  }

  @Post('pause')
  async pause(@Res() response: Response): Promise<void> {
    upstreamAnswer.send(
      response,
      await this.replay.pause(upstreamAnswer.correlationIdOf(response)),
    );
  }

  @Post('resume')
  async resume(@Res() response: Response): Promise<void> {
    upstreamAnswer.send(
      response,
      await this.replay.resume(upstreamAnswer.correlationIdOf(response)),
    );
  }
}
