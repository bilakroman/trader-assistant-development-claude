export interface HttpResponse {
  readonly status: number;
  json(): Promise<unknown>;
}

export type HttpMethod = 'GET' | 'POST' | 'DELETE';

/** Port for same-origin requests to the gateway. A transport failure rejects; any status resolves. */
export interface Fetcher {
  request(method: HttpMethod, path: string, body?: unknown): Promise<HttpResponse>;
}

/** Fetcher backed by the browser fetch API; the session cookie travels with same-origin requests. */
export class BrowserFetcher implements Fetcher {
  async request(method: HttpMethod, path: string, body?: unknown): Promise<HttpResponse> {
    const headers: Record<string, string> = { Accept: 'application/json' };
    const init: RequestInit = { method, headers, credentials: 'same-origin' };
    if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      init.body = JSON.stringify(body);
    }
    return fetch(path, init);
  }
}
