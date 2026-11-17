import { StrategyEvent, StrategyEventRecord } from '../domain/StrategyEvent';
import { InvalidPayloadError } from './errors';
import { GatewayHttp } from './GatewayHttp';
import { PayloadReader } from './payload';

const RUNS_PATH = '/api/v1/runs';

/** Stored events of a run (gateway.openapi.yaml, /api/v1/runs/{run_id}/events). */
export class EventsClient {
  constructor(
    private readonly http: GatewayHttp,
    private readonly reader: PayloadReader = new PayloadReader(),
  ) {}

  /** Every stored event of the run, following next_after_sequence until it is null. */
  async listAll(runId: string): Promise<readonly StrategyEvent[]> {
    const events: StrategyEvent[] = [];
    let after = 0;
    for (;;) {
      const query = new URLSearchParams({ after_sequence: String(after) });
      const body = this.reader.record(
        await this.http.call('GET', `${RUNS_PATH}/${runId}/events?${query.toString()}`),
        'event page',
      );
      for (const item of this.reader.array(body['items'], 'event page items')) {
        events.push(
          new StrategyEvent(this.reader.record(item, 'event') as unknown as StrategyEventRecord),
        );
      }
      const next = body['next_after_sequence'];
      if (next === null) {
        return events;
      }
      if (typeof next !== 'number' || next <= after) {
        throw new InvalidPayloadError('next_after_sequence does not advance');
      }
      after = next;
    }
  }
}
