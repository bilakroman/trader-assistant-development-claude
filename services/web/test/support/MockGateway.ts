import { randomUUID } from 'node:crypto';
import { Fetcher, HttpMethod, HttpResponse } from '../../src/api/Fetcher';
import { CandleRecord } from '../../src/domain/Candle';
import { RunRecord } from '../../src/domain/RunState';
import { StrategyEventRecord } from '../../src/domain/StrategyEvent';
import { ContractSchemas } from './ContractSchemas';
import { Fixtures } from './fixtures';

const INSTRUMENT = 'EURUSD';
const ACTIVE = ['starting', 'running', 'stopping'];
const EVENT_PAGE_SIZE = 2;

interface Failure {
  readonly status: number;
  readonly code: string;
}

/**
 * The REST half of a gateway that follows contracts/openapi/gateway.openapi.yaml: sessions, candles
 * per timeframe, runs with their 409/404/400 rules and paged events. Every body it returns is
 * validated against the authoritative schemas, so a drift of the test data from the contract fails.
 */
export class MockGateway implements Fetcher {
  readonly requests: string[] = [];
  readonly candles = new Map<string, CandleRecord[]>();
  readonly events: StrategyEventRecord[] = [];
  readonly runs: RunRecord[] = [];
  validSession = true;
  /** The answer of GET /api/v1/source; tests replace it to play a replay. */
  source: Record<string, unknown> = {
    mode: 'generator',
    source: 'synthetic',
    instrument: INSTRUMENT,
    state: 'running',
  };
  private readonly schemas = new ContractSchemas();
  private readonly failures = new Map<string, Failure[]>();

  constructor() {
    this.candles.set('M1', [...Fixtures.history().items]);
    this.candles.set('M3', Fixtures.candles('M3', '2026-01-04T21:00:00Z', 300));
    this.candles.set('M5', Fixtures.candles('M5', '2026-01-04T21:00:00Z', 300));
    this.candles.set('M15', Fixtures.candles('M15', '2026-01-03T05:00:00Z', 300));
    this.candles.set('H1', Fixtures.candles('H1', '2025-12-24T00:00:00Z', 300));
  }

  /** The next request whose "METHOD path" starts with `prefix` is answered with this problem. */
  failNext(prefix: string, status: number, code: string): void {
    this.failures.set(prefix, [...(this.failures.get(prefix) ?? []), { status, code }]);
  }

  /** Every request whose "METHOD path" starts with `prefix` fails until `restore`. */
  failAlways(prefix: string, status: number, code: string): void {
    this.failures.set(
      prefix,
      Array.from({ length: 1000 }, () => ({ status, code })),
    );
  }

  restore(prefix: string): void {
    this.failures.delete(prefix);
  }

  requestsMatching(prefix: string): string[] {
    return this.requests.filter((request) => request.startsWith(prefix));
  }

  addRun(overrides: Partial<RunRecord> = {}): RunRecord {
    const run = Fixtures.run({ run_id: randomUUID(), ...overrides });
    this.runs.push(run);
    return run;
  }

  addEvent(overrides: Partial<StrategyEventRecord> = {}): StrategyEventRecord {
    const event = Fixtures.event({ event_id: randomUUID(), ...overrides });
    this.events.push(event);
    return event;
  }

  request(method: HttpMethod, path: string, body?: unknown): Promise<HttpResponse> {
    const label = `${method} ${path}`;
    this.requests.push(label);
    const failure = this.nextFailure(label);
    if (failure !== undefined) {
      return Promise.resolve(this.problem(failure.status, failure.code));
    }
    const url = new URL(path, 'http://gateway');
    if (url.pathname === '/api/v1/session') {
      return Promise.resolve(this.session(method, body));
    }
    if (!this.validSession) {
      return Promise.resolve(this.problem(401, 'UNAUTHORIZED'));
    }
    return Promise.resolve(this.route(method, url, body));
  }

  private route(method: HttpMethod, url: URL, body: unknown): HttpResponse {
    const parts = url.pathname.split('/').filter((part) => part !== '');
    if (method === 'GET' && url.pathname === '/api/v1/candles') {
      return this.listCandles(url);
    }
    if (method === 'GET' && url.pathname === '/api/v1/source') {
      expectValid(this.schemas.source(), this.source, 'source');
      return this.ok(200, this.source);
    }
    if (method === 'POST' && url.pathname === '/api/v1/source/pause') {
      return this.setReplayState('paused');
    }
    if (method === 'POST' && url.pathname === '/api/v1/source/resume') {
      return this.setReplayState('running');
    }
    if (method === 'GET' && url.pathname === '/api/v1/runs/latest') {
      return this.ok(200, { run: this.runs.at(-1) ?? null });
    }
    if (method === 'POST' && url.pathname === '/api/v1/runs') {
      return this.startRun(body);
    }
    const runId = parts[3] ?? '';
    if (method === 'POST' && parts[4] === 'stop') {
      return this.stopRun(runId);
    }
    if (method === 'GET' && parts[4] === 'events') {
      return this.listEvents(runId, url);
    }
    return this.problem(404, 'NOT_FOUND');
  }

  private session(method: HttpMethod, body: unknown): HttpResponse {
    if (method === 'DELETE') {
      this.validSession = false;
      return { status: 204, json: () => Promise.resolve(null) };
    }
    if (method === 'POST') {
      const credentials = body as { username?: string; password?: string };
      if (credentials.username !== 'owner' || credentials.password !== 'secret') {
        return this.problem(401, 'UNAUTHORIZED');
      }
      this.validSession = true;
    }
    return this.validSession
      ? this.ok(200, { username: 'owner', idle_timeout_seconds: 1800 })
      : this.problem(401, 'UNAUTHORIZED');
  }

  private setReplayState(state: 'paused' | 'running'): HttpResponse {
    if (this.source['mode'] !== 'replay' || this.source['state'] === 'finished') {
      return this.problem(409, 'CONFLICT');
    }
    this.source = { ...this.source, state };
    expectValid(this.schemas.source(), this.source, 'source');
    return this.ok(200, this.source);
  }

  private listCandles(url: URL): HttpResponse {
    const items = this.candles.get(url.searchParams.get('timeframe') ?? '');
    if (url.searchParams.get('instrument') !== INSTRUMENT || items === undefined) {
      return this.problem(404, 'NOT_FOUND');
    }
    return this.ok(200, { items });
  }

  private startRun(body: unknown): HttpResponse {
    const request = body as Record<string, unknown>;
    if (typeof request['instrument'] !== 'string' || Object.keys(request).length !== 1) {
      return this.problem(400, 'VALIDATION_FAILED');
    }
    if (request['instrument'] !== INSTRUMENT) {
      return this.problem(404, 'NOT_FOUND');
    }
    if (this.runs.some((run) => ACTIVE.includes(run.state))) {
      return this.problem(409, 'CONFLICT');
    }
    const run = this.addRun({
      state: 'starting',
      state_version: 1,
      created_at: new Date(Date.parse('2026-01-05T05:00:00Z') + this.runs.length * 60_000)
        .toISOString()
        .replace('.000Z', 'Z'),
    });
    return this.ok(202, run);
  }

  private stopRun(runId: string): HttpResponse {
    const index = this.runs.findIndex((run) => run.run_id === runId);
    const run = this.runs[index];
    if (run === undefined) {
      return this.problem(404, 'NOT_FOUND');
    }
    if (ACTIVE.includes(run.state) && run.state !== 'stopping') {
      const stopping = { ...run, state: 'stopping', state_version: run.state_version + 1 };
      this.runs[index] = stopping;
      return this.ok(202, stopping);
    }
    return this.ok(202, run);
  }

  private listEvents(runId: string, url: URL): HttpResponse {
    const after = Number(url.searchParams.get('after_sequence') ?? '0');
    const stored = this.events
      .filter((event) => event.run_id === runId && event.sequence > after)
      .sort((a, b) => a.sequence - b.sequence);
    const items = stored.slice(0, EVENT_PAGE_SIZE);
    const last = items.at(-1);
    const hasMore = stored.length > items.length;
    return this.ok(200, { items, next_after_sequence: hasMore && last ? last.sequence : null });
  }

  private nextFailure(label: string): Failure | undefined {
    for (const [prefix, queue] of this.failures) {
      if (label.startsWith(prefix) && queue.length > 0) {
        return queue.shift();
      }
    }
    return undefined;
  }

  private ok(status: number, body: unknown): HttpResponse {
    this.assertValid(body);
    return { status, json: () => Promise.resolve(body) };
  }

  private problem(status: number, code: string): HttpResponse {
    const body = {
      type: `https://trader-assistant.local/problems/${code.toLowerCase()}`,
      title: code,
      status,
      code,
      retryable: status === 502,
      correlation_id: randomUUID(),
    };
    expectValid(this.schemas.problem(), body, 'problem');
    return { status, json: () => Promise.resolve(body) };
  }

  /** Bodies of runs, events and candles are checked against their schemas. */
  private assertValid(body: unknown): void {
    const record = body as Record<string, unknown> | null;
    if (record === null) {
      return;
    }
    if (typeof record['run_id'] === 'string' && 'state_version' in record) {
      expectValid(this.schemas.run(), body, 'run');
    }
    if (record['run'] !== undefined && record['run'] !== null) {
      expectValid(this.schemas.run(), record['run'], 'latest run');
    }
    for (const item of (record['items'] as unknown[] | undefined) ?? []) {
      const entry = item as Record<string, unknown>;
      if ('event_id' in entry) {
        expectValid(this.schemas.strategyEvent(), entry, 'event');
      } else {
        expectValid(this.schemas.candle(), entry, 'candle');
      }
    }
  }
}

const expectValid = (check: (data: unknown) => boolean, body: unknown, what: string): void => {
  if (!check(body)) {
    throw new Error(`mock gateway: ${what} breaks its contract schema: ${JSON.stringify(body)}`);
  }
};
