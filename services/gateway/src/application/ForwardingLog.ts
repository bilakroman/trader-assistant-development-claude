import { UpstreamUnavailableError } from './errors';
import { Logger, UpstreamResult } from './ports';

/** Logs one line per forwarded request, with the correlation id; the failure of an upstream is logged as an error. */
export class ForwardingLog {
  constructor(
    private readonly logger: Logger,
    private readonly service: string,
  ) {}

  async around(
    correlationId: string,
    what: string,
    forward: () => Promise<UpstreamResult>,
  ): Promise<UpstreamResult> {
    try {
      const result = await forward();
      this.logger.info(`${what} forwarded`, {
        correlation_id: correlationId,
        upstream: this.service,
        upstream_status: result.status,
      });
      return result;
    } catch (error) {
      if (error instanceof UpstreamUnavailableError) {
        this.logger.error(`${this.service} unavailable`, {
          correlation_id: correlationId,
          reason: error.message,
        });
      }
      throw error;
    }
  }
}
