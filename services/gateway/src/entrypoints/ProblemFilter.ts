import { ArgumentsHost, Catch, ExceptionFilter, HttpException, Inject } from '@nestjs/common';
import type { Response } from 'express';
import { AccessDeniedError, UpstreamUnavailableError } from '../application/errors';
import { IdGenerator, Logger } from '../application/ports';
import { ValidationError } from '../domain/errors';
import { ID_GENERATOR, LOGGER } from './tokens';

type ProblemCode = 'VALIDATION_FAILED' | 'NOT_FOUND' | 'UPSTREAM_UNAVAILABLE' | 'INTERNAL_ERROR';

interface Problem {
  readonly status: number;
  readonly code: ProblemCode;
  readonly title: string;
  readonly detail: string;
  readonly retryable: boolean;
}

const HTTP_BAD_REQUEST = 400;
const HTTP_FORBIDDEN = 403;
const HTTP_NOT_FOUND = 404;
const HTTP_INTERNAL_ERROR = 500;
const HTTP_BAD_GATEWAY = 502;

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
    if (problem.status >= HTTP_INTERNAL_ERROR && problem.status !== HTTP_BAD_GATEWAY) {
      this.logger.error('request failed', {
        correlation_id: correlationId,
        reason: exception instanceof Error ? exception.message : 'unknown error',
      });
    }
    response
      .status(problem.status)
      .type('application/problem+json')
      .setHeader('X-Correlation-Id', correlationId)
      .send({
        type: 'about:blank',
        title: problem.title,
        status: problem.status,
        detail: problem.detail,
        code: problem.code,
        retryable: problem.retryable,
        correlation_id: correlationId,
      });
  }

  private toProblem(exception: unknown): Problem {
    if (exception instanceof ValidationError) {
      return this.problem(
        HTTP_BAD_REQUEST,
        'VALIDATION_FAILED',
        'Validation failed',
        exception.message,
        false,
      );
    }
    if (exception instanceof UpstreamUnavailableError) {
      return this.problem(
        HTTP_BAD_GATEWAY,
        'UPSTREAM_UNAVAILABLE',
        'Upstream unavailable',
        'market-data is unavailable',
        true,
      );
    }
    if (exception instanceof AccessDeniedError) {
      // error.schema.json has no code for a refusal; INTERNAL_ERROR is the closest. AllowAll never refuses.
      return this.problem(HTTP_FORBIDDEN, 'INTERNAL_ERROR', 'Forbidden', exception.message, false);
    }
    if (exception instanceof HttpException) {
      return this.fromHttpException(exception);
    }
    return this.problem(
      HTTP_INTERNAL_ERROR,
      'INTERNAL_ERROR',
      'Internal error',
      'unexpected error',
      false,
    );
  }

  private fromHttpException(exception: HttpException): Problem {
    const status = exception.getStatus();
    if (status === HTTP_NOT_FOUND) {
      return this.problem(status, 'NOT_FOUND', 'Not found', 'no such resource', false);
    }
    if (status < HTTP_INTERNAL_ERROR) {
      return this.problem(status, 'VALIDATION_FAILED', 'Bad request', exception.message, false);
    }
    return this.problem(status, 'INTERNAL_ERROR', 'Internal error', 'unexpected error', false);
  }

  private problem(
    status: number,
    code: ProblemCode,
    title: string,
    detail: string,
    retryable: boolean,
  ): Problem {
    return { status, code, title, detail, retryable };
  }
}
