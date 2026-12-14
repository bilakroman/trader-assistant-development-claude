import { describe, expect, it } from 'vitest';
import { CandlesClient } from '../../../src/api/CandlesClient';
import {
  ApiProblemError,
  InvalidPayloadError,
  NetworkError,
  UnauthorizedError,
} from '../../../src/api/errors';
import { EventsClient } from '../../../src/api/EventsClient';
import { GatewayHttp } from '../../../src/api/GatewayHttp';
import { RunsClient } from '../../../src/api/RunsClient';
import { RuntimeConfigClient } from '../../../src/api/RuntimeConfigClient';
import { SessionClient } from '../../../src/api/SessionClient';
import { SourceClient } from '../../../src/api/SourceClient';
import { InvalidModelError } from '../../../src/domain/errors';
import { HttpMethod, HttpResponse } from '../../../src/api/Fetcher';
import { MockGateway } from '../../support/MockGateway';
import { Fixtures } from '../../support/fixtures';

const RUN = '3f2a9c1e-7b4d-4e8a-9a55-1c2d3e4f5a6b';

const setup = () => {
  const gateway = new MockGateway();
  const http = new GatewayHttp(gateway);
  return {
    gateway,
    session: new SessionClient(http),
    candles: new CandlesClient(http),
    runs: new RunsClient(http),
    events: new EventsClient(http),
    source: new SourceClient(http),
  };
};

describe('SessionClient', () => {
  it('logs in with the credentials and returns the session', async () => {
    const { gateway, session } = setup();

    const result = await session.login('owner', 'secret');

    expect(result).toEqual({ username: 'owner', idleTimeoutSeconds: 1800 });
    expect(gateway.requests).toEqual(['POST /api/v1/session']);
  });

  it('rejects wrong credentials with UnauthorizedError', async () => {
    const { session } = setup();

    await expect(session.login('owner', 'wrong')).rejects.toBeInstanceOf(UnauthorizedError);
  });

  it('reports a missing session as UnauthorizedError', async () => {
    const { gateway, session } = setup();
    gateway.validSession = false;

    await expect(session.current()).rejects.toBeInstanceOf(UnauthorizedError);
  });

  it('logs out, also without a session', async () => {
    const { gateway, session } = setup();
    await session.logout();
    gateway.validSession = false;

    await expect(session.logout()).resolves.toBeUndefined();
  });
});

describe('CandlesClient', () => {
  it('requests the history of the instrument and timeframe and returns the candles in order', async () => {
    const { gateway, candles } = setup();

    const result = await candles.fetch('EURUSD', 'M1');

    expect(gateway.requests).toEqual(['GET /api/v1/candles?instrument=EURUSD&timeframe=M1']);
    expect(result).toHaveLength(Fixtures.history().items.length);
    expect(result[0]?.openTime).toBe('2026-01-05T00:00:00Z');
  });

  it('turns a 502 problem into an ApiProblemError with its code', async () => {
    const { gateway, candles } = setup();
    gateway.failNext('GET /api/v1/candles', 502, 'UPSTREAM_UNAVAILABLE');

    const failure = await candles.fetch('EURUSD', 'M1').catch((error: unknown) => error);

    expect(failure).toBeInstanceOf(ApiProblemError);
    expect((failure as ApiProblemError).hasCode('UPSTREAM_UNAVAILABLE')).toBe(true);
    expect((failure as ApiProblemError).retryable).toBe(true);
  });

  it('reports 401 as UnauthorizedError whatever the endpoint', async () => {
    const { gateway, candles } = setup();
    gateway.validSession = false;

    await expect(candles.fetch('EURUSD', 'M1')).rejects.toBeInstanceOf(UnauthorizedError);
  });

  it('reports an unreachable gateway as NetworkError', async () => {
    const http = new GatewayHttp({ request: () => Promise.reject(new Error('offline')) });

    await expect(new CandlesClient(http).fetch('EURUSD', 'M1')).rejects.toBeInstanceOf(
      NetworkError,
    );
  });

  it('rejects a body without items', async () => {
    const http = new GatewayHttp({
      request: () => Promise.resolve({ status: 200, json: () => Promise.resolve({}) }),
    });

    await expect(new CandlesClient(http).fetch('EURUSD', 'M1')).rejects.toBeInstanceOf(
      InvalidPayloadError,
    );
  });
});

describe('RunsClient', () => {
  it('returns null while no run exists', async () => {
    const { runs } = setup();

    await expect(runs.latest()).resolves.toBeNull();
  });

  it('returns the latest run', async () => {
    const { gateway, runs } = setup();
    gateway.addRun({ state: 'stopped', state_reason: 'user_request' });

    const run = await runs.latest();

    expect(run?.state).toBe('stopped');
    expect(run?.reason).toBe('user_request');
  });

  it('starts a run with the instrument only', async () => {
    const { runs } = setup();

    const run = await runs.start('EURUSD');

    expect(run.state).toBe('starting');
    expect(run.timeframe.name).toBe('M5');
  });

  it('refuses a second start with the CONFLICT problem', async () => {
    const { runs } = setup();
    await runs.start('EURUSD');

    const failure = await runs.start('EURUSD').catch((error: unknown) => error);

    expect((failure as ApiProblemError).hasCode('CONFLICT')).toBe(true);
  });

  it('stops a run, and a second stop leaves it unchanged', async () => {
    const { runs } = setup();
    const started = await runs.start('EURUSD');

    const first = await runs.stop(started.runId);
    const second = await runs.stop(started.runId);

    expect(first.state).toBe('stopping');
    expect(second.stateVersion).toBe(first.stateVersion);
  });
});

describe('EventsClient', () => {
  it('pages until next_after_sequence is null', async () => {
    const { gateway, events } = setup();
    for (const sequence of [1, 2, 3, 4, 5]) {
      gateway.addEvent({ run_id: RUN, sequence });
    }

    const result = await events.listAll(RUN);

    expect(result.map((event) => event.sequence)).toEqual([1, 2, 3, 4, 5]);
    expect(gateway.requests).toEqual([
      `GET /api/v1/runs/${RUN}/events?after_sequence=0`,
      `GET /api/v1/runs/${RUN}/events?after_sequence=2`,
      `GET /api/v1/runs/${RUN}/events?after_sequence=4`,
    ]);
  });

  it('returns nothing for a run without events', async () => {
    const { events } = setup();

    await expect(events.listAll(RUN)).resolves.toEqual([]);
  });

  it('stops a cursor that does not advance instead of looping', async () => {
    const http = new GatewayHttp({
      request: () =>
        Promise.resolve({
          status: 200,
          json: () => Promise.resolve({ items: [], next_after_sequence: 0 }),
        }),
    });

    await expect(new EventsClient(http).listAll(RUN)).rejects.toBeInstanceOf(InvalidPayloadError);
  });
});

describe('SourceClient', () => {
  it('reads the source state of the generator', async () => {
    const { gateway, source } = setup();

    const state = await source.current();

    expect(gateway.requests).toEqual(['GET /api/v1/source']);
    expect(state.text).toBe('Synthetic data');
    expect(state.isReplay()).toBe(false);
  });

  it('pauses and resumes a replay and returns the state of the answer', async () => {
    const { gateway, source } = setup();
    gateway.source = {
      mode: 'replay',
      source: 'histdata',
      instrument: 'EURUSD',
      state: 'running',
    };

    const paused = await source.pause();
    const resumed = await source.resume();

    expect(gateway.requests).toEqual(['POST /api/v1/source/pause', 'POST /api/v1/source/resume']);
    expect(paused.isPaused()).toBe(true);
    expect(resumed.isPaused()).toBe(false);
  });

  it('reads the position of a replay', async () => {
    const { gateway, source } = setup();
    gateway.source = {
      mode: 'replay',
      source: 'histdata',
      instrument: 'EURUSD',
      state: 'running',
      cursor_time: '2025-01-02T08:01:00Z',
    };

    const state = await source.current();

    expect(state.isReplay()).toBe(true);
    expect(state.cursorTime).toBe('2025-01-02T08:01:00Z');
  });

  it('reports a failed upstream as an API problem', async () => {
    const { gateway, source } = setup();
    gateway.failNext('GET /api/v1/source', 502, 'UPSTREAM_UNAVAILABLE');

    await expect(source.current()).rejects.toBeInstanceOf(ApiProblemError);
  });

  it('reports a missing session as UnauthorizedError', async () => {
    const { gateway, source } = setup();
    gateway.validSession = false;

    await expect(source.current()).rejects.toBeInstanceOf(UnauthorizedError);
  });
});

class StaticFetcher {
  constructor(
    private readonly status: number,
    private readonly body: () => Promise<unknown>,
  ) {}

  request(method: HttpMethod, path: string): Promise<HttpResponse> {
    expect([method, path]).toEqual(['GET', '/config.json']);
    return Promise.resolve({ status: this.status, json: this.body });
  }
}

describe('RuntimeConfigClient', () => {
  const load = (status: number, body: () => Promise<unknown>) =>
    new RuntimeConfigClient(new StaticFetcher(status, body)).load();

  it('reads /config.json', async () => {
    const config = await load(200, () =>
      Promise.resolve({ instrument: 'GBPUSD', update_interval_ms: 200, freshness_floor_ms: 5000 }),
    );

    expect([config.instrument, config.updateIntervalMs, config.freshnessFloorMs]).toEqual([
      'GBPUSD',
      200,
      5000,
    ]);
  });

  it('says what is missing when the file lacks keys', async () => {
    await expect(load(200, () => Promise.resolve({ instrument: 'EURUSD' }))).rejects.toThrow(
      'update_interval_ms, freshness_floor_ms',
    );
  });

  it('reports a missing file', async () => {
    await expect(load(404, () => Promise.resolve({}))).rejects.toThrow('/config.json answered 404');
  });

  it('reports a body that is not JSON, for example the page served instead of the file', async () => {
    await expect(
      load(200, () => Promise.reject(new SyntaxError('not json'))),
    ).rejects.toBeInstanceOf(InvalidModelError);
  });

  it('reports a request that cannot be made', async () => {
    const failing = { request: () => Promise.reject(new Error('offline')) };

    await expect(new RuntimeConfigClient(failing).load()).rejects.toThrow('could not be read');
  });
});
