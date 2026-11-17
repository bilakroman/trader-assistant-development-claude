import { GatewayHttp } from './GatewayHttp';
import { PayloadReader } from './payload';

const SESSION_PATH = '/api/v1/session';

export interface Session {
  readonly username: string;
  readonly idleTimeoutSeconds: number;
}

/** Login, session check and logout (gateway.openapi.yaml, /api/v1/session). */
export class SessionClient {
  constructor(
    private readonly http: GatewayHttp,
    private readonly reader: PayloadReader = new PayloadReader(),
  ) {}

  async login(username: string, password: string): Promise<Session> {
    return this.toSession(await this.http.call('POST', SESSION_PATH, { username, password }));
  }

  /** Rejects with UnauthorizedError when there is no valid session. */
  async current(): Promise<Session> {
    return this.toSession(await this.http.call('GET', SESSION_PATH));
  }

  /** Idempotent: answered 204 also without a session. */
  async logout(): Promise<void> {
    await this.http.call('DELETE', SESSION_PATH);
  }

  private toSession(body: unknown): Session {
    const record = this.reader.record(body, 'session');
    return {
      username: this.reader.string(record['username'], 'session username'),
      idleTimeoutSeconds: Number(record['idle_timeout_seconds']),
    };
  }
}
