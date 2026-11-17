export type ProblemCode =
  | 'VALIDATION_FAILED'
  | 'UNAUTHORIZED'
  | 'FORBIDDEN'
  | 'NOT_FOUND'
  | 'UPSTREAM_UNAVAILABLE'
  | 'INTERNAL_ERROR';

/** One kind of error answer (error.schema.json), without the correlation id of the request. */
export class Problem {
  constructor(
    readonly status: number,
    readonly code: ProblemCode,
    readonly title: string,
    readonly detail: string,
    readonly retryable: boolean,
  ) {}

  /** The application/problem+json body. */
  bodyFor(correlationId: string): object {
    return {
      type: 'about:blank',
      title: this.title,
      status: this.status,
      detail: this.detail,
      code: this.code,
      retryable: this.retryable,
      correlation_id: correlationId,
    };
  }
}

const HTTP_BAD_REQUEST = 400;
const HTTP_UNAUTHORIZED = 401;
const HTTP_FORBIDDEN = 403;
const HTTP_NOT_FOUND = 404;
const HTTP_INTERNAL_ERROR = 500;
const HTTP_BAD_GATEWAY = 502;

/** The problems the gateway itself raises; REST errors and refused WebSocket handshakes share them. */
export class Problems {
  validation(detail: string): Problem {
    return new Problem(HTTP_BAD_REQUEST, 'VALIDATION_FAILED', 'Validation failed', detail, false);
  }

  unauthorized(): Problem {
    return new Problem(
      HTTP_UNAUTHORIZED,
      'UNAUTHORIZED',
      'Unauthorized',
      'a valid session is required',
      false,
    );
  }

  forbidden(): Problem {
    return new Problem(HTTP_FORBIDDEN, 'FORBIDDEN', 'Forbidden', 'access denied', false);
  }

  notFound(): Problem {
    return new Problem(HTTP_NOT_FOUND, 'NOT_FOUND', 'Not found', 'no such resource', false);
  }

  upstreamUnavailable(service: string): Problem {
    return new Problem(
      HTTP_BAD_GATEWAY,
      'UPSTREAM_UNAVAILABLE',
      'Upstream unavailable',
      `${service} is unavailable`,
      true,
    );
  }

  internal(): Problem {
    return new Problem(
      HTTP_INTERNAL_ERROR,
      'INTERNAL_ERROR',
      'Internal error',
      'unexpected error',
      false,
    );
  }
}

export const problems = new Problems();
