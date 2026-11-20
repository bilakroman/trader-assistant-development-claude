import { Controller, Get, Inject, Res, UseGuards } from '@nestjs/common';
import type { Response } from 'express';
import { GetMarketSource } from '../application/GetMarketSource';
import { AccessGuard } from './AccessGuard';
import { GET_MARKET_SOURCE } from './tokens';
import { upstreamAnswer } from './UpstreamAnswer';

/** GET /api/v1/source: translation only, proxied to market-data. */
@Controller('api/v1/source')
@UseGuards(AccessGuard)
export class SourceController {
  constructor(@Inject(GET_MARKET_SOURCE) private readonly getSource: GetMarketSource) {}

  @Get()
  async show(@Res() response: Response): Promise<void> {
    upstreamAnswer.send(
      response,
      await this.getSource.execute(upstreamAnswer.correlationIdOf(response)),
    );
  }
}
