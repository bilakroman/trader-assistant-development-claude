import {
  ApiProblemError,
  InvalidPayloadError,
  NetworkError,
  UnauthorizedError,
} from './errors';
import { Fetcher, HttpMethod } from './Fetcher';
import { PayloadReader } from './payload';

const HTTP_NO_CONTENT = 204;
const HTTP_UNAUTHORIZED = 401;
const HTTP_FIRST_ERROR = 400;
const FALLBACK_CODE = 'INTERNAL_ERROR';

/** Sends requests to the gateway and turns every failure into a typed error. */
export class GatewayHttp {
  constructor(
    private readonly fetcher: Fetcher,
    private readonly reader: PayloadReader = new PayloadReader(),
  ) {}

  /** The parsed body of a success, or null for 204. */
  async call(method: HttpMethod, path: string, body?: unknown): Promise<unknown> {
    const label = `${method} ${path.split('?')[0] ?? path}`;
    let response;
    try {
      response = await this.fetcher.request(method, path, body);
    } catch {
      throw new NetworkError(`${label} could not reach the gateway`);
    }
    if (response.status === HTTP_UNAUTHORIZED) {
      throw new UnauthorizedError(`${label} answered 401`);
    }
    if (response.status === HTTP_NO_CONTENT) {
      return null;
    }
    const parsed = await this.parse(response, label);
    if (response.status >= HTTP_FIRST_ERROR) {
      throw this.problem(parsed, response.status, label);
    }
    return parsed;
  }

  private async parse(response: { json(): Promise<unknown> }, label: string): Promise<unknown> {
    try {
      return await response.json();
    } catch {
      throw new InvalidPayloadError(`${label} answered a body that is not JSON`);
    }
  }

  private problem(body: unknown, status: number, label: string): ApiProblemError {
    const record = this.reader.record(body, 'problem');
    const code = typeof record['code'] === 'string' ? record['code'] : FALLBACK_CODE;
    return new ApiProblemError(
      `${label} answered ${String(status)} ${code}`,
      status,
      code,
      record['retryable'] === true,
    );
  }
}
