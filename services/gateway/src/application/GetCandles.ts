import { CandleQuery } from '../domain/CandleQuery';
import { UpstreamUnavailableError } from './errors';
import { CandleHistoryClient, Logger } from './ports';

/** Use case: validate the query, forward it to market-data, return the upstream body unchanged. */
export class GetCandles {
  constructor(
    private readonly history: CandleHistoryClient,
    private readonly logger: Logger,
  ) {}

  /** Throws ValidationError for an invalid query and UpstreamUnavailableError when market-data fails. */
  async execute(
    rawQuery: Readonly<Record<string, unknown>>,
    correlationId: string,
  ): Promise<string> {
    const query = CandleQuery.parse(rawQuery);
    try {
      const body = await this.history.fetchCandles(query, correlationId);
      this.logger.info('candles forwarded', { correlation_id: correlationId });
      return body;
    } catch (error) {
      if (error instanceof UpstreamUnavailableError) {
        this.logger.error('market-data unavailable', {
          correlation_id: correlationId,
          reason: error.message,
        });
      }
      throw error;
    }
  }
}
