export interface HttpResponse {
  readonly status: number;
  json(): Promise<unknown>;
}

/** Port for same-origin GET requests. */
export interface Fetcher {
  get(path: string): Promise<HttpResponse>;
}

/** Fetcher backed by the browser fetch API. */
export class BrowserFetcher implements Fetcher {
  async get(path: string): Promise<HttpResponse> {
    return fetch(path, { headers: { Accept: 'application/json' } });
  }
}
