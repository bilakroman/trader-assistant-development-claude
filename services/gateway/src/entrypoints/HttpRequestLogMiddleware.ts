import { Inject, Injectable, NestMiddleware } from '@nestjs/common';
import type { NextFunction, Request, Response } from 'express';
import { Logger } from '../application/ports';
import { LOGGER } from './tokens';

const UNMATCHED_ROUTE = 'unmatched';
const NANOSECONDS_PER_SECOND = 1e9;
const OPERATIONAL_PATHS: readonly string[] = ['/health/live', '/health/ready', '/metrics'];

/**
 * Logs one line per served request with the path template (never the concrete path), status, duration and
 * correlation id. Probe and scrape requests arrive every few seconds and are logged at debug level only.
 */
@Injectable()
export class HttpRequestLogMiddleware implements NestMiddleware {
  constructor(@Inject(LOGGER) private readonly logger: Logger) {}

  use(request: Request, response: Response, next: NextFunction): void {
    const started = process.hrtime.bigint();
    response.on('finish', () => {
      const seconds = Number(process.hrtime.bigint() - started) / NANOSECONDS_PER_SECOND;
      const pathTemplate =
        (request.route as { path?: string } | undefined)?.path ?? UNMATCHED_ROUTE;
      const fields = {
        correlation_id: (response.locals as { correlationId?: string }).correlationId,
        method: request.method,
        path_template: pathTemplate,
        status: response.statusCode,
        duration_seconds: seconds,
      };
      if (OPERATIONAL_PATHS.includes(pathTemplate)) {
        this.logger.debug('request served', fields);
        return;
      }
      this.logger.info('request served', fields);
    });
    next();
  }
}
