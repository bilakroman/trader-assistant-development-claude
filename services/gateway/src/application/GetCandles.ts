import { CandleQuery } from '../domain/CandleQuery';
import { UpstreamService, UpstreamResult, Logger } from './ports';
import { ForwardingLog } from './ForwardingLog';

export const CANDLES_PATH = '/api/v1/candles';

/** Use case: validate the query, forward it to market-data, return the upstream answer unchanged. */
export class GetCandles {
  private readonly log: ForwardingLog;

  constructor(
    private readonly marketData: UpstreamService,
    logger: Logger,
  ) {
    this.log = new ForwardingLog(logger, 'market-data');
  }

  /** Throws ValidationError for an invalid query and UpstreamUnavailableError when market-data fails. */
  async execute(
    rawQuery: Readonly<Record<string, unknown>>,
    correlationId: string,
  ): Promise<UpstreamResult> {
    const query = CandleQuery.parse(rawQuery);
    return this.log.around(correlationId, 'candles', () =>
      this.marketData.forward({
        method: 'GET',
        path: CANDLES_PATH,
        query: query.toQueryString(),
        correlationId,
      }),
    );
  }
}
