import { SourceRecord, SourceState } from '../domain/SourceState';
import { GatewayHttp } from './GatewayHttp';
import { PayloadReader } from './payload';

const SOURCE_PATH = '/api/v1/source';

/** Source of the market data and replay position (gateway.openapi.yaml, /api/v1/source). */
export class SourceClient {
  constructor(
    private readonly http: GatewayHttp,
    private readonly reader: PayloadReader = new PayloadReader(),
  ) {}

  async current(): Promise<SourceState> {
    const body = this.reader.record(await this.http.call('GET', SOURCE_PATH), 'source');
    return SourceState.fromRecord(body as unknown as SourceRecord);
  }
}
