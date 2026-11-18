import { RunId } from '../domain/RunId';
import { StartRunRequest } from '../domain/StartRunRequest';
import { ForwardingLog } from './ForwardingLog';
import { Logger, UpstreamResult, UpstreamService } from './ports';

const RUNS_PATH = '/api/v1/runs';

/** Use cases of the run endpoints: validate, forward to strategy-management, return its answer unchanged. */
export class RunsProxy {
  private readonly log: ForwardingLog;

  constructor(
    private readonly management: UpstreamService,
    logger: Logger,
  ) {
    this.log = new ForwardingLog(logger, 'strategy-management');
  }

  /** Throws ValidationError for an invalid body. */
  async startRun(rawBody: unknown, correlationId: string): Promise<UpstreamResult> {
    const request = StartRunRequest.parse(rawBody);
    return this.log.around(correlationId, 'run start', () =>
      this.management.forward({
        method: 'POST',
        path: RUNS_PATH,
        query: '',
        body: JSON.stringify(request),
        correlationId,
      }),
    );
  }

  async latestRun(correlationId: string): Promise<UpstreamResult> {
    return this.log.around(correlationId, 'latest run', () =>
      this.management.forward({
        method: 'GET',
        path: `${RUNS_PATH}/latest`,
        query: '',
        correlationId,
      }),
    );
  }

  /** Throws ValidationError when the run id is not a UUID. */
  async getRun(rawRunId: unknown, correlationId: string): Promise<UpstreamResult> {
    const runId = RunId.of(rawRunId);
    return this.log.around(correlationId, 'run', () =>
      this.management.forward({
        method: 'GET',
        path: `${RUNS_PATH}/${runId.text}`,
        query: '',
        correlationId,
      }),
    );
  }

  /** Throws ValidationError when the run id is not a UUID. */
  async stopRun(rawRunId: unknown, correlationId: string): Promise<UpstreamResult> {
    const runId = RunId.of(rawRunId);
    return this.log.around(correlationId, 'run stop', () =>
      this.management.forward({
        method: 'POST',
        path: `${RUNS_PATH}/${runId.text}/stop`,
        query: '',
        correlationId,
      }),
    );
  }
}
