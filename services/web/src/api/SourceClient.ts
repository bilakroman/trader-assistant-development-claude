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
    return this.stateFrom(await this.http.call('GET', SOURCE_PATH));
  }

  /** The state of the source after the request (POST /api/v1/source/pause). */
  async pause(): Promise<SourceState> {
    return this.stateFrom(await this.http.call('POST', `${SOURCE_PATH}/pause`));
  }

  /** The state of the source after the request (POST /api/v1/source/resume). */
  async resume(): Promise<SourceState> {
    return this.stateFrom(await this.http.call('POST', `${SOURCE_PATH}/resume`));
  }

  private stateFrom(answer: unknown): SourceState {
    const body = this.reader.record(answer, 'source');
    return SourceState.fromRecord(body as unknown as SourceRecord);
  }
}
