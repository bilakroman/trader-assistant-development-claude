import { Candle, CandleRecord } from '../domain/Candle';
import { InvalidPayloadError, RestRequestError } from './errors';
import { Fetcher } from './Fetcher';
import { PayloadReader } from './payload';

const HTTP_OK = 200;
const CANDLES_PATH = '/api/v1/candles';

/** Client of the gateway REST API (contracts/openapi/gateway.openapi.yaml). */
export class RestClient {
  constructor(
    private readonly fetcher: Fetcher,
    private readonly reader: PayloadReader = new PayloadReader(),
  ) {}

  /** Candle history, oldest first, as returned by the gateway for the default range. */
  async fetchCandles(instrument: string, timeframe: string): Promise<readonly Candle[]> {
    const query = new URLSearchParams({ instrument, timeframe });
    const response = await this.fetcher.get(`${CANDLES_PATH}?${query.toString()}`);
    if (response.status !== HTTP_OK) {
      throw new RestRequestError(`GET ${CANDLES_PATH} answered ${String(response.status)}`);
    }
    const body = this.reader.record(await response.json(), 'candle list');
    const items = body['items'];
    if (!Array.isArray(items)) {
      throw new InvalidPayloadError('candle list has no items array');
    }
    return items.map(
      (item: unknown) => new Candle(this.reader.record(item, 'candle') as unknown as CandleRecord),
    );
  }
}
