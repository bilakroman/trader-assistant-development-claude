import { Fetcher, HttpResponse } from '../../src/api/Fetcher';

/** Fake REST transport: the test decides when and how the pending request is answered. */
export class FakeFetcher implements Fetcher {
  readonly requests: string[] = [];
  private pending: ((response: HttpResponse) => void) | null = null;
  private failure: ((reason: Error) => void) | null = null;

  get(path: string): Promise<HttpResponse> {
    this.requests.push(path);
    return new Promise<HttpResponse>((resolve, reject) => {
      this.pending = resolve;
      this.failure = reject;
    });
  }

  respond(status: number, body: unknown): void {
    this.pending?.({ status, json: () => Promise.resolve(body) });
  }

  fail(reason: Error): void {
    this.failure?.(reason);
  }
}
