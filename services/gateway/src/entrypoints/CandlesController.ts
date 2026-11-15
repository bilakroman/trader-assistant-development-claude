import { Controller, Get, Inject, Req, Res, UseGuards } from '@nestjs/common';
import type { Request, Response } from 'express';
import { GetCandles } from '../application/GetCandles';
import { AccessGuard } from './AccessGuard';
import { GET_CANDLES } from './tokens';

/** GET /api/v1/candles: translation only, the use case does the work. */
@Controller('api/v1/candles')
@UseGuards(AccessGuard)
export class CandlesController {
  constructor(@Inject(GET_CANDLES) private readonly getCandles: GetCandles) {}

  @Get()
  async list(@Req() request: Request, @Res() response: Response): Promise<void> {
    const locals = response.locals as { correlationId: string };
    const body = await this.getCandles.execute(request.query, locals.correlationId);
    response.status(200).type('application/json').send(body);
  }
}
