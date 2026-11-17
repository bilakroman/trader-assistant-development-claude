import { UpstreamUnavailableError } from '../application/errors';
import { UpstreamRequest, UpstreamResult, UpstreamService } from '../application/ports';

const CORRELATION_HEADER = 'X-Correlation-Id';
const UPSTREAM_TIMEOUT_MS = 5000;
const PROBLEM_CONTENT_TYPE = 'application/problem+json';
const JSON_CONTENT_TYPE = 'application/json';
const HTTP_OK = 200;
const HTTP_MULTIPLE_CHOICES = 300;
const HTTP_BAD_REQUEST = 400;
const HTTP_UNAUTHORIZED = 401;
const HTTP_FORBIDDEN = 403;
const HTTP_INTERNAL_ERROR = 500;

/**
 * HTTP client of one internal service. A 2xx answer and a 4xx problem body go back to the client unchanged;
 * everything else is the upstream being unavailable. An upstream 401 or 403 is not the client's session
 * problem, so it is never passed on.
 */
export class HttpUpstreamService implements UpstreamService {
  constructor(
    private readonly service: string,
    private readonly baseUrl: string,
  ) {}

  async forward(request: UpstreamRequest): Promise<UpstreamResult> {
    let response: Response;
    let body: string;
    try {
      response = await fetch(this.urlOf(request), {
        method: request.method,
        headers: this.headersOf(request),
        body: request.body,
        signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
      });
      body = await response.text();
    } catch (error) {
      throw new UpstreamUnavailableError(
        this.service,
        error instanceof Error ? error.message : 'request failed',
      );
    }
    const contentType = response.headers.get('content-type') ?? '';
    if (this.isPassedOn(response.status, contentType)) {
      return {
        status: response.status,
        contentType: contentType.startsWith(PROBLEM_CONTENT_TYPE)
          ? PROBLEM_CONTENT_TYPE
          : JSON_CONTENT_TYPE,
        body,
      };
    }
    throw new UpstreamUnavailableError(this.service, `answered ${String(response.status)}`);
  }

  private isPassedOn(status: number, contentType: string): boolean {
    if (status >= HTTP_OK && status < HTTP_MULTIPLE_CHOICES) {
      return true;
    }
    return (
      status >= HTTP_BAD_REQUEST &&
      status < HTTP_INTERNAL_ERROR &&
      status !== HTTP_UNAUTHORIZED &&
      status !== HTTP_FORBIDDEN &&
      contentType.startsWith(PROBLEM_CONTENT_TYPE)
    );
  }

  private urlOf(request: UpstreamRequest): string {
    const query = request.query === '' ? '' : `?${request.query}`;
    return `${this.baseUrl}${request.path}${query}`;
  }

  private headersOf(request: UpstreamRequest): Record<string, string> {
    const headers: Record<string, string> = {
      [CORRELATION_HEADER]: request.correlationId,
      Accept: JSON_CONTENT_TYPE,
    };
    if (request.body !== undefined) {
      headers['Content-Type'] = JSON_CONTENT_TYPE;
    }
    return headers;
  }
}
