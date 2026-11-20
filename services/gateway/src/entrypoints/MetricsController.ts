import { Controller, Get, Inject, Res } from '@nestjs/common';
import type { Response } from 'express';
import { PrometheusMetrics } from '../adapters/PrometheusMetrics';
import { METRICS } from './tokens';

/** GET /metrics: Prometheus text format, reachable on the internal network only (the web container never proxies it). */
@Controller('metrics')
export class MetricsController {
  constructor(@Inject(METRICS) private readonly metrics: PrometheusMetrics) {}

  @Get()
  async scrape(@Res() response: Response): Promise<void> {
    response
      .status(200)
      .type(this.metrics.contentType())
      .send(await this.metrics.render());
  }
}
