import { ArgumentsHost, Catch, ExceptionFilter, HttpException, Inject } from '@nestjs/common';
import type { Response } from 'express';
import {
  AccessDeniedError,
  InvalidCredentialsError,
  UnauthenticatedError,
  UpstreamUnavailableError,
} from '../application/errors';
import { IdGenerator, Logger } from '../application/ports';
import { ValidationError } from '../domain/errors';
import { Problem, problems } from './Problems';
import { ID_GENERATOR, LOGGER } from './tokens';

const HTTP_NOT_FOUND = 404;
const HTTP_INTERNAL_ERROR = 500;

/** Turns every error of a REST request into application/problem+json (error.schema.json). */
@Catch()
export class ProblemFilter implements ExceptionFilter {
  constructor(
    @Inject(ID_GENERATOR) private readonly ids: IdGenerator,
    @Inject(LOGGER) private readonly logger: Logger,
  ) {}

  catch(exception: unknown, host: ArgumentsHost): void {
    const response = host.switchToHttp().getResponse<Response>();
    const locals = response.locals as { correlationId?: string };
    const correlationId = locals.correlationId ?? this.ids.next();
    const problem = this.toProblem(exception);
    if (problem.status === HTTP_INTERNAL_ERROR) {
      this.logger.error('request failed', {
        correlation_id: correlationId,
        reason: exception instanceof Error ? exception.message : 'unknown error',
      });
    }
    response
      .status(problem.status)
      .type('application/problem+json')
      .setHeader('X-Correlation-Id', correlationId)
      .send(problem.bodyFor(correlationId));
  }

  private toProblem(exception: unknown): Problem {
    if (exception instanceof ValidationError) {
      return problems.validation(exception.message);
    }
    if (exception instanceof UpstreamUnavailableError) {
      return problems.upstreamUnavailable(exception.service);
    }
    if (exception instanceof UnauthenticatedError || exception instanceof InvalidCredentialsError) {
      return problems.unauthorized();
    }
    if (exception instanceof AccessDeniedError) {
      return problems.forbidden();
    }
    if (exception instanceof HttpException) {
      return this.fromHttpException(exception);
    }
    return problems.internal();
  }

  private fromHttpException(exception: HttpException): Problem {
    const status = exception.getStatus();
    if (status === HTTP_NOT_FOUND) {
      return problems.notFound();
    }
    if (status < HTTP_INTERNAL_ERROR) {
      return new Problem(status, 'VALIDATION_FAILED', 'Bad request', exception.message, false);
    }
    return problems.internal();
  }
}
