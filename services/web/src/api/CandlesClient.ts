import { Candle, CandleRecord } from '../domain/Candle';
import { GatewayHttp } from './GatewayHttp';
import { PayloadReader } from './payload';

const CANDLES_PATH = '/api/v1/candles';

/** Candle history (gateway.openapi.yaml, /api/v1/candles). */
export class CandlesClient {
  constructor(
    private readonly http: GatewayHttp,
    private readonly reader: PayloadReader = new PayloadReader(),
  ) {}

  /** Candles of the gateway's default range, oldest first. */
  async fetch(instrument: string, timeframe: string): Promise<readonly Candle[]> {
    const query = new URLSearchParams({ instrument, timeframe });
    const body = this.reader.record(
      await this.http.call('GET', `${CANDLES_PATH}?${query.toString()}`),
      'candle list',
    );
    return this.reader
      .array(body['items'], 'candle list items')
      .map((item) => new Candle(this.reader.record(item, 'candle') as unknown as CandleRecord));
  }
}
