import { ForwardingLog } from './ForwardingLog';
import { Logger, UpstreamResult, UpstreamService } from './ports';

export const SOURCE_PATH = '/api/v1/source';

/** Use case of GET /api/v1/source: forward to market-data, return its answer unchanged. */
export class GetMarketSource {
  private readonly log: ForwardingLog;

  constructor(
    private readonly marketData: UpstreamService,
    logger: Logger,
  ) {
    this.log = new ForwardingLog(logger, 'market-data');
  }

  /** Throws UpstreamUnavailableError when market-data fails. */
  async execute(correlationId: string): Promise<UpstreamResult> {
    return this.log.around(correlationId, 'source', () =>
      this.marketData.forward({
        method: 'GET',
        path: SOURCE_PATH,
        query: '',
        correlationId,
      }),
    );
  }
}
