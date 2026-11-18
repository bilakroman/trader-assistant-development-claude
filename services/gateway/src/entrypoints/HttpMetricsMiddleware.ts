import { Inject, Injectable, NestMiddleware } from '@nestjs/common';
import type { NextFunction, Request, Response } from 'express';
import { PrometheusMetrics } from '../adapters/PrometheusMetrics';
import { METRICS } from './tokens';

const UNMATCHED_ROUTE = 'unmatched';
const NANOSECONDS_PER_SECOND = 1e9;

/** Counts every request and measures its duration, labelled with the route template (never the concrete path). */
@Injectable()
export class HttpMetricsMiddleware implements NestMiddleware {
  constructor(@Inject(METRICS) private readonly metrics: PrometheusMetrics) {}

  use(request: Request, response: Response, next: NextFunction): void {
    const started = process.hrtime.bigint();
    response.on('finish', () => {
      const seconds = Number(process.hrtime.bigint() - started) / NANOSECONDS_PER_SECOND;
      const route = (request.route as { path?: string } | undefined)?.path ?? UNMATCHED_ROUTE;
      this.metrics.httpRequest(request.method, route, response.statusCode, seconds);
    });
    next();
  }
}
