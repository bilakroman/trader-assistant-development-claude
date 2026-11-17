import { Inject, Injectable, NestMiddleware } from '@nestjs/common';
import type { NextFunction, Request, Response } from 'express';
import { IdGenerator } from '../application/ports';
import { ID_GENERATOR } from './tokens';

export const CORRELATION_HEADER = 'x-correlation-id';
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Propagates a valid X-Correlation-Id or generates one, and returns it in the response. */
@Injectable()
export class CorrelationIdMiddleware implements NestMiddleware {
  constructor(@Inject(ID_GENERATOR) private readonly ids: IdGenerator) {}

  /** True for a UUID, the only correlation id that is propagated. */
  static isValid(value: string): boolean {
    return UUID_PATTERN.test(value);
  }

  use(request: Request, response: Response, next: NextFunction): void {
    const supplied = request.header(CORRELATION_HEADER);
    const correlationId =
      supplied !== undefined && CorrelationIdMiddleware.isValid(supplied)
        ? supplied
        : this.ids.next();
    response.locals['correlationId'] = correlationId;
    response.setHeader(CORRELATION_HEADER, correlationId);
    next();
  }
}
