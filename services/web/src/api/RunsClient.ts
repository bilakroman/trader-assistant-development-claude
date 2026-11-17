import { RunRecord, RunState } from '../domain/RunState';
import { GatewayHttp } from './GatewayHttp';
import { PayloadReader } from './payload';

const RUNS_PATH = '/api/v1/runs';

/** Run control and lookup (gateway.openapi.yaml, /api/v1/runs). */
export class RunsClient {
  constructor(
    private readonly http: GatewayHttp,
    private readonly reader: PayloadReader = new PayloadReader(),
  ) {}

  /** The latest run, active or not; null when no run exists yet. */
  async latest(): Promise<RunState | null> {
    const body = this.reader.record(
      await this.http.call('GET', `${RUNS_PATH}/latest`),
      'latest run',
    );
    return body['run'] === null ? null : this.toRun(body['run']);
  }

  /** Starts the default strategy on the instrument; the run timeframe is the strategy's (D-047). */
  async start(instrument: string): Promise<RunState> {
    return this.toRun(await this.http.call('POST', RUNS_PATH, { instrument }));
  }

  /** Idempotent stop request. */
  async stop(runId: string): Promise<RunState> {
    return this.toRun(await this.http.call('POST', `${RUNS_PATH}/${runId}/stop`));
  }

  private toRun(body: unknown): RunState {
    return new RunState(this.reader.record(body, 'run') as unknown as RunRecord);
  }
}
