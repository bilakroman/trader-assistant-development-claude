import { ForwardingLog } from './ForwardingLog';
import { SOURCE_PATH } from './GetMarketSource';
import { Logger, UpstreamResult, UpstreamService } from './ports';

/**
 * Use cases of POST /api/v1/source/pause and /resume: forward to market-data, which owns the replay,
 * and return its answer unchanged, the 409 of a replay that cannot be paused included.
 */
export class ReplayProxy {
  private readonly log: ForwardingLog;

  constructor(
    private readonly marketData: UpstreamService,
    logger: Logger,
  ) {
    this.log = new ForwardingLog(logger, 'market-data');
  }

  /** Throws UpstreamUnavailableError when market-data fails. */
  async pause(correlationId: string): Promise<UpstreamResult> {
    return this.post(correlationId, 'pause');
  }

  /** Throws UpstreamUnavailableError when market-data fails. */
  async resume(correlationId: string): Promise<UpstreamResult> {
    return this.post(correlationId, 'resume');
  }

  private post(correlationId: string, command: 'pause' | 'resume'): Promise<UpstreamResult> {
    return this.log.around(correlationId, `replay ${command}`, () =>
      this.marketData.forward({
        method: 'POST',
        path: `${SOURCE_PATH}/${command}`,
        query: '',
        correlationId,
      }),
    );
  }
}
