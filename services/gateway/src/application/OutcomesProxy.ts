import { EventsQuery } from '../domain/EventsQuery';
import { RunId } from '../domain/RunId';
import { ForwardingLog } from './ForwardingLog';
import { Logger, UpstreamResult, UpstreamService } from './ports';

/** Use case of GET /api/v1/runs/{run_id}/events: validate, forward to strategy-outcomes, return its answer unchanged. */
export class OutcomesProxy {
  private readonly log: ForwardingLog;

  constructor(
    private readonly outcomes: UpstreamService,
    logger: Logger,
  ) {
    this.log = new ForwardingLog(logger, 'strategy-outcomes');
  }

  /** Throws ValidationError for an invalid run id or query. */
  async listRunEvents(
    rawRunId: unknown,
    rawQuery: Readonly<Record<string, unknown>>,
    correlationId: string,
  ): Promise<UpstreamResult> {
    const runId = RunId.of(rawRunId);
    const query = EventsQuery.parse(rawQuery);
    return this.log.around(correlationId, 'run events', () =>
      this.outcomes.forward({
        method: 'GET',
        path: `/api/v1/runs/${runId.text}/events`,
        query: query.toQueryString(),
        correlationId,
      }),
    );
  }
}
