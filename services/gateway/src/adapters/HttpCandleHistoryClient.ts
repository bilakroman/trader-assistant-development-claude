import { UpstreamUnavailableError } from '../application/errors';
import { CandleHistoryClient } from '../application/ports';
import { CandleQuery } from '../domain/CandleQuery';

const CANDLES_PATH = '/api/v1/candles';
const LIVE_PATH = '/health/live';
const CORRELATION_HEADER = 'X-Correlation-Id';
const UPSTREAM_TIMEOUT_MS = 5000;
const PROBE_TIMEOUT_MS = 2000;
const HTTP_OK = 200;

/** HTTP client of the market-data internal API. */
export class HttpCandleHistoryClient implements CandleHistoryClient {
  constructor(private readonly baseUrl: string) {}

  async fetchCandles(query: CandleQuery, correlationId: string): Promise<string> {
    try {
      const response = await fetch(`${this.baseUrl}${CANDLES_PATH}?${query.toQueryString()}`, {
        headers: { [CORRELATION_HEADER]: correlationId, Accept: 'application/json' },
        signal: AbortSignal.timeout(UPSTREAM_TIMEOUT_MS),
      });
      if (response.status !== HTTP_OK) {
        throw new UpstreamUnavailableError(`market-data answered ${String(response.status)}`);
      }
      return await response.text();
    } catch (error) {
      if (error instanceof UpstreamUnavailableError) {
        throw error;
      }
      throw new UpstreamUnavailableError(error instanceof Error ? error.message : 'request failed');
    }
  }

  async isReachable(): Promise<boolean> {
    try {
      const response = await fetch(`${this.baseUrl}${LIVE_PATH}`, {
        signal: AbortSignal.timeout(PROBE_TIMEOUT_MS),
      });
      await response.body?.cancel();
      return response.ok;
    } catch {
      return false;
    }
  }
}
