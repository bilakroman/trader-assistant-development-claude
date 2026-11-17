import 'reflect-metadata';
import type { INestApplication } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { hash } from 'argon2';
import { Redis } from 'ioredis';
import { createHash, randomUUID } from 'node:crypto';
import { mkdtempSync, writeFileSync } from 'node:fs';
import type { Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { HmacSessionTokens } from '../../src/adapters/HmacSessionTokens';
import { AppModule } from '../../src/entrypoints/AppModule';
import {
  ContractSchemas,
  Frame,
  OpenApiDocument,
  secrets,
  StubAnswer,
  StubCall,
  StubProducers,
  StubService,
  WsClient,
} from './support';

const DEFAULT_BOOTSTRAP = 'kafka:9092';
const REDIS_HOST = process.env['REDIS_HOST'] ?? 'redis';
const READY_TIMEOUT_MS = 60_000;
const PROBE_INTERVAL_MS = 500;
const IDLE_TIMEOUT_SECONDS = 9;
const USERNAME = 'owner';
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const RUN_ID = '6f1c2a9e-3b7d-4c55-9a51-2d0f8e4b7c11';
const NOW = '2026-11-20T10:00:00Z';

const sleep = (ms: number): Promise<void> => new Promise((resolve) => setTimeout(resolve, ms));
const isType =
  (type: string) =>
  (frame: Frame): boolean =>
    frame.type === type;
const sequenceOf =
  (sequence: number) =>
  (frame: Frame): boolean =>
    (frame['payload'] as { sequence?: number } | undefined)?.sequence === sequence;
const runStateOf =
  (runId: string, version: number) =>
  (frame: Frame): boolean => {
    const payload = frame['payload'] as { run_id?: string; state_version?: number } | undefined;
    return payload?.run_id === runId && payload.state_version === version;
  };

const run = (state: string, version = 1): Record<string, unknown> => ({
  run_id: RUN_ID,
  strategy_id: 'every-fifth-candle',
  instrument: 'EURUSD',
  timeframe: 'M5',
  mode: 'live',
  state,
  state_version: version,
  created_at: NOW,
  updated_at: NOW,
});
const event = (sequence: number): Record<string, unknown> => ({
  event_id: randomUUID(),
  run_id: RUN_ID,
  strategy_id: 'every-fifth-candle',
  sequence,
  event_time: NOW,
  type: 'MARKER',
  content: { text: String(sequence) },
  details: { instrument: 'EURUSD', timeframe: 'M5' },
});
const problem = (status: number, code: string, call: StubCall): StubAnswer => ({
  status,
  body: {
    type: 'about:blank',
    title: code,
    status,
    detail: 'stub',
    code,
    retryable: false,
    correlation_id: call.correlationId,
  },
});
const CANDLE = {
  instrument: 'EURUSD',
  timeframe: 'M1',
  open_time: '2026-01-05T00:00:00Z',
  open: '1.08000',
  high: '1.08100',
  low: '1.07900',
  close: '1.08050',
  is_closed: true,
  source: 'synthetic',
  sequence: 1,
};

interface ApiAnswer {
  readonly status: number;
  readonly headers: Headers;
  readonly text: string;
  readonly json: unknown;
}

describe('gateway against stub internal services, Redis and Kafka of the compose stack', () => {
  const bootstrap = process.env['KAFKA_BOOTSTRAP'] ?? DEFAULT_BOOTSTRAP;
  const schemas = new ContractSchemas();
  const gatewayApi = new OpenApiDocument('gateway.openapi.yaml');
  const marketData = new StubService(new OpenApiDocument('market-data.openapi.yaml'), () => ({
    status: 200,
    body: { items: [CANDLE] },
  }));
  let runActive = false;
  const management = new StubService(
    new OpenApiDocument('strategy-management.openapi.yaml'),
    (call) => {
      if (call.method === 'POST' && call.url === '/api/v1/runs') {
        if (runActive) {
          return problem(409, 'CONFLICT', call);
        }
        runActive = true;
        return { status: 202, body: run('starting') };
      }
      if (call.url === '/api/v1/runs/latest') {
        return { status: 200, body: { run: runActive ? run('running', 2) : null } };
      }
      if (call.url.endsWith('/stop')) {
        return { status: 202, body: run('stopping', 3) };
      }
      return call.url.includes(RUN_ID)
        ? { status: 200, body: run('running', 2) }
        : problem(404, 'NOT_FOUND', call);
    },
  );
  const outcomes = new StubService(
    new OpenApiDocument('strategy-outcomes.openapi.yaml'),
    (call) => {
      const query = new URL(call.url, 'http://stub').searchParams;
      const after = Number(query.get('after_sequence') ?? 0);
      const limit = Number(query.get('limit') ?? 500);
      const items = [1, 2, 3]
        .filter((sequence) => sequence > after)
        .slice(0, limit)
        .map(event);
      const last = items.at(-1)?.['sequence'] as number | undefined;
      return {
        status: 200,
        body: { items, next_after_sequence: last !== undefined && last < 3 ? last : null },
      };
    },
  );
  const producers = new StubProducers(bootstrap);
  const logLines: Record<string, unknown>[] = [];
  const clients: WsClient[] = [];
  const password = randomUUID();
  const signingKey = randomUUID();
  let app: INestApplication;
  let httpUrl: string;
  let wsUrl: string;
  let control: WsClient;
  let redis: Redis;
  let nextSequence = 1000;

  const api = async (
    method: string,
    path: string,
    options: { cookie?: string; body?: unknown; headers?: Record<string, string> } = {},
  ): Promise<ApiAnswer> => {
    const headers: Record<string, string> = { ...options.headers };
    if (options.cookie !== undefined) {
      headers['Cookie'] = options.cookie;
    }
    if (options.body !== undefined) {
      headers['Content-Type'] = 'application/json';
    }
    const response = await fetch(`${httpUrl}${path}`, {
      method,
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
    const text = await response.text();
    const json: unknown = text === '' ? undefined : JSON.parse(text);
    const pathOnly = path.split('?')[0] ?? path;
    expect(gatewayApi.responseErrors(method, pathOnly, response.status, json)).toBe('');
    return { status: response.status, headers: response.headers, text, json };
  };
  const login = async (): Promise<string> => {
    const answer = await api('POST', '/api/v1/session', { body: { username: USERNAME, password } });
    expect(answer.status).toBe(200);
    return (answer.headers.get('set-cookie') ?? '').split(';')[0] ?? '';
  };
  const connect = async (cookie: string): Promise<WsClient> => {
    const client = await WsClient.connect(wsUrl, cookie);
    clients.push(client);
    return client;
  };
  const sequence = (): number => {
    nextSequence += 1;
    return nextSequence;
  };

  /** Publishes probes until the control connection sees one: the consumers then deliver from the latest offset. */
  const warmUp = async (channel: 'candles' | 'strategy_events' | 'runs'): Promise<void> => {
    const deadline = Date.now() + READY_TIMEOUT_MS;
    const type = { candles: 'candle', strategy_events: 'strategy_event', runs: 'run' }[channel];
    while (Date.now() < deadline) {
      if (channel === 'candles') {
        await producers.candle(sequence());
      } else if (channel === 'strategy_events') {
        await producers.strategyEvent(sequence());
      } else {
        await producers.runState(randomUUID(), 1, 'starting');
      }
      try {
        await control.next(isType(type), PROBE_INTERVAL_MS);
        return;
      } catch {
        // not delivered yet: the consumer group is still joining
      }
    }
    throw new Error(`consumer of ${channel} never delivered a probe`);
  };

  beforeAll(async () => {
    const directory = mkdtempSync(join(tmpdir(), 'gateway-it-'));
    const accountFile = join(directory, 'app_account');
    const signingKeyFile = join(directory, 'session_signing_key');
    writeFileSync(
      accountFile,
      `${USERNAME}:${await hash(password, { type: 2, memoryCost: 19456, timeCost: 2, parallelism: 1 })}\n`,
    );
    writeFileSync(signingKeyFile, signingKey);
    const urls = {
      marketData: await marketData.start(),
      management: await management.start(),
      outcomes: await outcomes.start(),
    };
    await producers.connect();
    redis = new Redis({
      host: REDIS_HOST,
      username: 'gateway',
      password: secrets.read('redis_gateway_password'),
      enableReadyCheck: false,
    });
    app = await NestFactory.create(
      AppModule.register({
        environment: {
          KAFKA_BOOTSTRAP: bootstrap,
          KAFKA_USERNAME: 'gateway',
          KAFKA_PASSWORD_FILE: secrets.pathOf('kafka_gateway_password'),
          REDIS_HOST,
          REDIS_PASSWORD_FILE: secrets.pathOf('redis_gateway_password'),
          APP_ACCOUNT_FILE: accountFile,
          SESSION_SIGNING_KEY_FILE: signingKeyFile,
          SESSION_IDLE_TIMEOUT_SECONDS: String(IDLE_TIMEOUT_SECONDS),
          MARKET_DATA_URL: urls.marketData,
          STRATEGY_MANAGEMENT_URL: urls.management,
          STRATEGY_OUTCOMES_URL: urls.outcomes,
          LOG_LEVEL: 'info',
        },
        writeLog: (line) => {
          logLines.push(JSON.parse(line) as Record<string, unknown>);
        },
      }),
      { logger: false },
    );
    await app.listen(0, '127.0.0.1');
    const port = ((app.getHttpServer() as Server).address() as AddressInfo).port;
    httpUrl = `http://127.0.0.1:${String(port)}`;
    wsUrl = `ws://127.0.0.1:${String(port)}/ws`;

    const deadline = Date.now() + READY_TIMEOUT_MS;
    while ((await fetch(`${httpUrl}/health/ready`)).status !== 200) {
      if (Date.now() > deadline) {
        throw new Error('gateway did not become ready');
      }
      await sleep(PROBE_INTERVAL_MS);
    }
    control = await connect(await login());
    control.subscribe('candles');
    control.subscribe('strategy_events');
    control.subscribe('runs');
    for (let answers = 0; answers < 3; answers += 1) {
      await control.next(isType('subscribed'));
    }
    await warmUp('candles');
    await warmUp('strategy_events');
    await warmUp('runs');
  }, 2 * READY_TIMEOUT_MS);

  afterAll(async () => {
    clients.forEach((client) => {
      client.close();
    });
    await app.close();
    await producers.disconnect();
    redis.disconnect();
    await Promise.all([marketData.stop(), management.stop(), outcomes.stop()]);
  });

  afterEach(() => {
    expect(marketData.violations).toEqual([]);
    expect(management.violations).toEqual([]);
    expect(outcomes.violations).toEqual([]);
  });

  describe('without a session', () => {
    const protectedOperations = gatewayApi
      .concretePaths(RUN_ID)
      .filter(
        ({ method, path }) =>
          path.startsWith('/api/') && !(path === '/api/v1/session' && method !== 'GET'),
      );

    it('has operations to check', () => {
      expect(protectedOperations.length).toBeGreaterThanOrEqual(7);
    });

    it.each(protectedOperations)(
      'AC-I2-02: $method $path is 401 UNAUTHORIZED problem+json',
      async ({ method, path }) => {
        const answer = await api(method, path, method === 'POST' ? { body: {} } : {});

        expect(answer.status).toBe(401);
        expect(answer.headers.get('content-type')).toContain('application/problem+json');
        expect(answer.json).toMatchObject({ code: 'UNAUTHORIZED', retryable: false });
        expect(schemas.problemErrors(answer.json)).toBe('');
      },
    );

    it('refuses a forged cookie and a signed cookie of a session that does not exist', async () => {
      const unknown = new HmacSessionTokens(signingKey).issue().cookieValue;
      const forged = new HmacSessionTokens('another-key').issue().cookieValue;

      for (const cookieValue of [unknown, forged, 'garbage']) {
        const answer = await api('GET', '/api/v1/candles?instrument=EURUSD&timeframe=M1', {
          cookie: `ta_session=${cookieValue}`,
        });
        expect(answer.status).toBe(401);
      }
    });

    it('AC-I2-02: refuses the WebSocket upgrade with 401 and a problem body', async () => {
      const refusal = await WsClient.refusal(wsUrl);

      expect(refusal.status).toBe(401);
      expect(refusal.contentType).toBe('application/problem+json');
      expect(refusal.body).toMatchObject({ code: 'UNAUTHORIZED' });
      expect(schemas.problemErrors(refusal.body)).toBe('');
    });

    it('serves liveness without a session', async () => {
      expect((await fetch(`${httpUrl}/health/live`)).status).toBe(200);
    });
  });

  describe('login and logout', () => {
    it('opens a session: 200, the session body and a cookie with the attributes of the contract', async () => {
      const answer = await api('POST', '/api/v1/session', {
        body: { username: USERNAME, password },
      });

      const cookie = answer.headers.get('set-cookie') ?? '';
      expect(answer.status).toBe(200);
      expect(answer.json).toEqual({
        username: USERNAME,
        idle_timeout_seconds: IDLE_TIMEOUT_SECONDS,
      });
      expect(cookie).toMatch(/^ta_session=[^;]+; Path=\/; HttpOnly; SameSite=Strict$/);
    });

    it('stores the session in Redis under its SHA-256 with the idle timeout as TTL', async () => {
      const cookie = await login();
      const sessionId = cookie.replace('ta_session=', '').split('.')[0] ?? '';

      const key = `session:${createHash('sha256').update(sessionId).digest('hex')}`;

      expect(await redis.get(key)).toBe(USERNAME);
      expect(await redis.ttl(key)).toBeGreaterThan(0);
      expect(await redis.ttl(key)).toBeLessThanOrEqual(IDLE_TIMEOUT_SECONDS);
    });

    it('answers a wrong password and an unknown user alike with 401 and no cookie', async () => {
      const wrong = await api('POST', '/api/v1/session', {
        body: { username: USERNAME, password: 'not-the-password' },
      });
      const unknown = await api('POST', '/api/v1/session', {
        body: { username: 'nobody', password },
      });

      for (const answer of [wrong, unknown]) {
        expect(answer.status).toBe(401);
        expect(answer.headers.get('set-cookie')).toBeNull();
        expect(answer.json).toMatchObject({ code: 'UNAUTHORIZED' });
        expect(schemas.problemErrors(answer.json)).toBe('');
      }
      expect((wrong.json as { detail: string }).detail).toBe(
        (unknown.json as { detail: string }).detail,
      );
    });

    it.each([{}, { username: USERNAME }, { username: USERNAME, password, extra: 1 }])(
      'answers the invalid login body %j with 400 VALIDATION_FAILED',
      async (body) => {
        const answer = await api('POST', '/api/v1/session', { body });

        expect(answer.status).toBe(400);
        expect(answer.json).toMatchObject({ code: 'VALIDATION_FAILED' });
      },
    );

    it('writes audit lines without the password, the session id or the reason a login failed', async () => {
      await api('POST', '/api/v1/session', { body: { username: USERNAME, password: 'oops-1' } });
      const cookie = await login();
      await api('DELETE', '/api/v1/session', { cookie });

      const audit = logLines.filter((line) => line['audit'] === true);
      const actions = audit.map((line) => line['action']);
      expect(actions).toEqual(expect.arrayContaining(['login', 'login_failed', 'logout']));
      for (const line of audit) {
        expect(line).toMatchObject({ level: 'info', service: 'gateway' });
        expect(typeof line['username']).toBe('string');
      }
      const everything = JSON.stringify(logLines);
      expect(everything).not.toContain(password);
      expect(everything).not.toContain('oops-1');
      expect(everything).not.toContain(cookie.replace('ta_session=', '').split('.')[0]);
    });

    it('GET /api/v1/session answers 200 for a valid session', async () => {
      const cookie = await login();

      const answer = await api('GET', '/api/v1/session', { cookie });

      expect(answer.status).toBe(200);
      expect(answer.json).toEqual({
        username: USERNAME,
        idle_timeout_seconds: IDLE_TIMEOUT_SECONDS,
      });
    });

    it('logout is 204 with the cookie cleared, deletes the session and is idempotent', async () => {
      const cookie = await login();

      const first = await api('DELETE', '/api/v1/session', { cookie });
      const second = await api('DELETE', '/api/v1/session', { cookie });
      const withoutCookie = await api('DELETE', '/api/v1/session');
      const after = await api('GET', '/api/v1/session', { cookie });

      for (const answer of [first, second, withoutCookie]) {
        expect(answer.status).toBe(204);
        expect(answer.headers.get('set-cookie')).toMatch(
          /^ta_session=; .*Expires=Thu, 01 Jan 1970/,
        );
      }
      expect(after.status).toBe(401);
    });

    it('logout closes every WebSocket connection of the session with 4401 and nobody else', async () => {
      const cookie = await login();
      const first = await connect(cookie);
      const second = await connect(cookie);
      const bystander = await connect(await login());

      await api('DELETE', '/api/v1/session', { cookie });

      expect(await first.closed()).toBe(4401);
      expect(await second.closed()).toBe(4401);
      expect(bystander.isOpen).toBe(true);
      expect((await WsClient.refusal(wsUrl, cookie)).status).toBe(401);
    });
  });

  describe('REST proxies', () => {
    it('forwards candles with the correlation id and returns the upstream body unchanged', async () => {
      const cookie = await login();
      const correlationId = randomUUID();

      const answer = await api('GET', '/api/v1/candles?instrument=EURUSD&timeframe=M1&limit=5', {
        cookie,
        headers: { 'X-Correlation-Id': correlationId },
      });

      expect(answer.status).toBe(200);
      expect(answer.json).toEqual({ items: [CANDLE] });
      expect(answer.headers.get('x-correlation-id')).toBe(correlationId);
      expect(marketData.calls.at(-1)).toMatchObject({
        url: '/api/v1/candles?instrument=EURUSD&timeframe=M1&limit=5',
        correlationId,
      });
      expect(logLines.some((line) => line['correlation_id'] === correlationId)).toBe(true);
    });

    it('generates a correlation id when the request has none', async () => {
      const answer = await api('GET', '/api/v1/candles?instrument=EURUSD&timeframe=M1', {
        cookie: await login(),
      });

      const generated = answer.headers.get('x-correlation-id') ?? '';
      expect(generated).toMatch(UUID_PATTERN);
      expect(marketData.calls.at(-1)?.correlationId).toBe(generated);
    });

    it('NC-I1-01: a candle request without instrument is 400 VALIDATION_FAILED', async () => {
      const answer = await api('GET', '/api/v1/candles?timeframe=M1', { cookie: await login() });

      expect(answer.status).toBe(400);
      expect(answer.json).toMatchObject({ code: 'VALIDATION_FAILED', retryable: false });
    });

    it('passes the problem body of an upstream 404 through unchanged', async () => {
      marketData.respondWith((call) => problem(404, 'NOT_FOUND', call));
      const correlationId = randomUUID();

      const answer = await api('GET', '/api/v1/candles?instrument=XXXXXX&timeframe=M1', {
        cookie: await login(),
        headers: { 'X-Correlation-Id': correlationId },
      });
      marketData.respondWith(() => ({ status: 200, body: { items: [CANDLE] } }));

      expect(answer.status).toBe(404);
      expect(answer.json).toMatchObject({
        code: 'NOT_FOUND',
        correlation_id: correlationId,
        detail: 'stub',
      });
    });

    it('starts, reads and stops a run through strategy-management', async () => {
      const cookie = await login();
      const correlationId = randomUUID();

      const started = await api('POST', '/api/v1/runs', {
        cookie,
        body: { instrument: 'EURUSD' },
        headers: { 'X-Correlation-Id': correlationId },
      });
      const conflict = await api('POST', '/api/v1/runs', {
        cookie,
        body: { instrument: 'EURUSD' },
      });
      const latest = await api('GET', '/api/v1/runs/latest', { cookie });
      const one = await api('GET', `/api/v1/runs/${RUN_ID}`, { cookie });
      const stopped = await api('POST', `/api/v1/runs/${RUN_ID}/stop`, { cookie });

      expect(started.status).toBe(202);
      expect(started.json).toMatchObject({ run_id: RUN_ID, state: 'starting', timeframe: 'M5' });
      expect(management.calls.find((call) => call.correlationId === correlationId)?.body).toEqual({
        instrument: 'EURUSD',
      });
      expect(conflict.status).toBe(409);
      expect(conflict.json).toMatchObject({ code: 'CONFLICT' });
      expect(latest.json).toMatchObject({ run: { run_id: RUN_ID } });
      expect(one.json).toMatchObject({ run_id: RUN_ID });
      expect(stopped.status).toBe(202);
      runActive = false;
    });

    it('answers an unknown run with the 404 of strategy-management and a malformed id with 400', async () => {
      const cookie = await login();
      const calls = management.calls.length;

      const unknown = await api('GET', `/api/v1/runs/${randomUUID()}`, { cookie });
      const malformed = await api('GET', '/api/v1/runs/not-a-uuid', { cookie });
      const malformedStop = await api('POST', '/api/v1/runs/not-a-uuid/stop', { cookie });
      const badStart = await api('POST', '/api/v1/runs', {
        cookie,
        body: { instrument: 'eurusd' },
      });

      expect(unknown.status).toBe(404);
      expect(malformed.status).toBe(400);
      expect(malformedStop.status).toBe(400);
      expect(badStart.status).toBe(400);
      expect(management.calls.length).toBe(calls + 1);
    });

    it('pages through stored events and passes only the documented parameters', async () => {
      const cookie = await login();

      const first = await api('GET', `/api/v1/runs/${RUN_ID}/events?limit=2`, { cookie });
      const second = await api('GET', `/api/v1/runs/${RUN_ID}/events?after_sequence=2&limit=2`, {
        cookie,
      });
      const invalid = await api('GET', `/api/v1/runs/${RUN_ID}/events?limit=0`, { cookie });

      expect((first.json as { items: unknown[] }).items).toHaveLength(2);
      expect((first.json as { next_after_sequence: number }).next_after_sequence).toBe(2);
      expect(second.json).toMatchObject({ next_after_sequence: null });
      expect(invalid.status).toBe(400);
      expect(outcomes.calls.map((call) => call.url)).toEqual(
        expect.arrayContaining([
          `/api/v1/runs/${RUN_ID}/events?limit=2`,
          `/api/v1/runs/${RUN_ID}/events?after_sequence=2&limit=2`,
        ]),
      );
    });

    it('answers 502 UPSTREAM_UNAVAILABLE, retryable, when an upstream answers 500', async () => {
      management.respondWith((call) => problem(500, 'INTERNAL_ERROR', call));
      const cookie = await login();

      const answer = await api('GET', '/api/v1/runs/latest', { cookie });
      management.respondWith(() => ({ status: 200, body: { run: null } }));

      expect(answer.status).toBe(502);
      expect(answer.json).toMatchObject({ code: 'UPSTREAM_UNAVAILABLE', retryable: true });
      expect(schemas.problemErrors(answer.json)).toBe('');
    });
  });

  describe('WebSocket', () => {
    it('delivers candle, strategy event and run frames valid against the schema after subscribing', async () => {
      const client = await connect(await login());
      client.subscribe('candles');
      client.subscribe('strategy_events');
      client.subscribe('runs');
      const subscribed = [
        await client.next(isType('subscribed')),
        await client.next(isType('subscribed')),
        await client.next(isType('subscribed')),
      ];

      const candleSequence = sequence();
      const eventSequence = sequence();
      const runId = randomUUID();
      await producers.candle(candleSequence);
      await producers.strategyEvent(eventSequence);
      await producers.runState(runId, 1, 'starting');
      await producers.runState(runId, 2, 'running');
      // Candle and event frames come from different topics and may arrive in either order.
      const [candle, marker] = await client.nextAll([
        sequenceOf(candleSequence),
        isType('strategy_event'),
      ]);
      const starting = await client.next(runStateOf(runId, 1));
      const running = await client.next(runStateOf(runId, 2));

      for (const frame of [...subscribed, candle, marker, starting, running]) {
        expect(schemas.serverFrameErrors(frame)).toBe('');
      }
      expect(subscribed[2]).toEqual({ type: 'subscribed', subscription: { channel: 'runs' } });
      expect(starting.type).toBe('run');
      expect(running['payload']).toMatchObject({ state: 'running' });
    });

    it('drops an older or repeated state_version of a run', async () => {
      const client = await connect(await login());
      client.subscribe('runs');
      await client.next(isType('subscribed'));
      const runId = randomUUID();

      await producers.runState(runId, 3, 'stopping');
      await producers.runState(runId, 2, 'running');
      await producers.runState(runId, 3, 'stopping');
      await producers.runState(runId, 4, 'stopped');
      await client.next(runStateOf(runId, 3));
      await client.next(runStateOf(runId, 4));

      expect(await client.framesDuringQuietPeriod()).toEqual([]);
    });

    it('does not send run messages to a connection that has not subscribed to runs', async () => {
      const client = await connect(await login());
      client.subscribe('candles');
      await client.next(isType('subscribed'));
      const runId = randomUUID();

      await producers.runState(runId, 1, 'starting');
      await control.next(runStateOf(runId, 1));

      // The live market-data feed of the stack keeps sending candles to this subscription; only run frames matter here.
      const frames = await client.framesDuringQuietPeriod();
      expect(frames.filter((frame) => frame.type !== 'candle')).toEqual([]);
    });

    it('stops the flow after unsubscribe and does not replay earlier messages', async () => {
      const before = sequence();
      await producers.candle(before);
      await control.next(sequenceOf(before));
      const client = await connect(await login());

      client.subscribe('candles');
      await client.next(isType('subscribed'));
      client.subscribe('candles', 'unsubscribe');
      const answer = await client.next(isType('unsubscribed'));
      const stopped = sequence();
      await producers.candle(stopped);
      await control.next(sequenceOf(stopped));

      expect(schemas.serverFrameErrors(answer)).toBe('');
      expect(await client.framesDuringQuietPeriod()).toEqual([]);
    });

    it('NC-I1-04: an invalid frame is answered with an error frame and the connection stays open', async () => {
      const client = await connect(await login());

      client.sendText('this is not json');
      client.sendText(
        JSON.stringify({ action: 'subscribe', subscription: { channel: 'candles' } }),
      );
      client.sendText(
        JSON.stringify({
          action: 'subscribe',
          subscription: { channel: 'runs', instrument: 'EURUSD' },
        }),
      );
      const frames = [
        await client.next(isType('error')),
        await client.next(isType('error')),
        await client.next(isType('error')),
      ];
      client.subscribe('candles');
      const subscribed = await client.next(isType('subscribed'));

      expect(client.isOpen).toBe(true);
      for (const frame of [...frames, subscribed]) {
        expect(schemas.serverFrameErrors(frame)).toBe('');
      }
    });

    it('answers unsubscribe of an unknown subscription with UNKNOWN_SUBSCRIPTION', async () => {
      const client = await connect(await login());

      client.subscribe('runs', 'unsubscribe');
      const answer = await client.next(isType('error'));

      expect(answer).toMatchObject({ code: 'UNKNOWN_SUBSCRIPTION' });
    });

    it('NC-I1-03: logs a malformed message with topic, partition and offset, skips it and delivers the next candle', async () => {
      const client = await connect(await login());
      client.subscribe('candles');
      await client.next(isType('subscribed'));

      await producers.malformedCandle();
      const valid = sequence();
      await producers.candle(valid);

      // The live market-data feed also sends candles; the one produced here must arrive after the malformed message.
      expect((await client.next(sequenceOf(valid)))['payload']).toMatchObject({ sequence: valid });
      const skipped = logLines.find(
        (line) => line['level'] === 'error' && line['topic'] === 'market.candles.v1',
      );
      expect(skipped).toMatchObject({
        topic: 'market.candles.v1',
        partition: 0,
        service: 'gateway',
      });
      expect(skipped?.['offset']).toEqual(expect.any(String));
    });
  });

  describe('idle timeout of ' + String(IDLE_TIMEOUT_SECONDS) + ' s', () => {
    const idleMs = IDLE_TIMEOUT_SECONDS * 1000;

    it('is restarted by REST requests, and a session left alone expires with a session_expired audit line', async () => {
      const busy = await login();
      const idle = await login();

      for (let round = 0; round < 3; round += 1) {
        await sleep(idleMs / 2);
        expect((await api('GET', '/api/v1/session', { cookie: busy })).status).toBe(200);
      }

      expect((await api('GET', '/api/v1/session', { cookie: idle })).status).toBe(401);
      expect(
        logLines.some((line) => line['audit'] === true && line['action'] === 'session_expired'),
      ).toBe(true);
    }, 60_000);

    it('does not run out while a WebSocket connection is open, and counts from the last closed one', async () => {
      const cookie = await login();
      const first = await connect(cookie);
      const second = await connect(cookie);

      await sleep(idleMs + 3000);
      const whileOpen = await api('GET', '/api/v1/session', { cookie });
      first.close();
      await sleep(500);
      const withOneOpen = await api('GET', '/api/v1/session', { cookie });
      second.close();
      await second.closed();
      await sleep(idleMs + 3000);
      const afterClose = await api('GET', '/api/v1/session', { cookie });

      expect(whileOpen.status).toBe(200);
      expect(withOneOpen.status).toBe(200);
      expect(first.closedWith).toBeDefined();
      expect(afterClose.status).toBe(401);
    }, 60_000);

    it('closes the connections of a session that ended in Redis with 4401 at the periodic check', async () => {
      const cookie = await login();
      const sessionId = cookie.replace('ta_session=', '').split('.')[0] ?? '';
      const client = await connect(cookie);
      await sleep(500);

      await redis.del(`session:${createHash('sha256').update(sessionId).digest('hex')}`);

      expect(await client.closed(15_000)).toBe(4401);
    }, 30_000);
  });

  describe('operations', () => {
    it('reports readiness with the Kafka consumers and Redis, and not with the upstream services', async () => {
      await Promise.all([marketData.stop(), management.stop(), outcomes.stop()]);

      const response = await fetch(`${httpUrl}/health/ready`);
      const cookie = await login();
      const candles = await api('GET', '/api/v1/candles?instrument=EURUSD&timeframe=M1', {
        cookie,
      });
      const runs = await api('GET', '/api/v1/runs/latest', { cookie });
      const events = await api('GET', `/api/v1/runs/${RUN_ID}/events`, { cookie });

      expect(response.status).toBe(200);
      expect(await response.json()).toEqual({
        status: 'ok',
        checks: { kafka_consumers: 'ok', redis: 'ok' },
      });
      for (const answer of [candles, runs, events]) {
        expect(answer.status).toBe(502);
        expect(answer.json).toMatchObject({ code: 'UPSTREAM_UNAVAILABLE', retryable: true });
        expect(schemas.problemErrors(answer.json)).toBe('');
      }
      expect((await fetch(`${httpUrl}/health/live`)).status).toBe(200);
    });

    it('exposes the metrics of docs/design.md without identifiers in the labels', async () => {
      const response = await fetch(`${httpUrl}/metrics`);
      const text = await response.text();

      expect(response.status).toBe(200);
      expect(response.headers.get('content-type')).toContain('text/plain');
      expect(text).toMatch(/^ws_connections \d+/m);
      expect(text).toContain('ws_messages_sent_total{type="run"}');
      expect(text).toContain('ws_messages_sent_total{type="candle"}');
      expect(text).toContain('ws_buffer_overflow_total 0');
      expect(text).toContain('login_attempts_total{result="success"}');
      expect(text).toContain('login_attempts_total{result="failure"}');
      expect(text).toContain(
        'http_requests_total{method="GET",route="/api/v1/runs/:runId",status="200"}',
      );
      expect(text).toContain('http_request_duration_seconds_bucket');
      expect(text).toContain('process_cpu_user_seconds_total');
      const labelled = text.split('\n').filter((line) => line.startsWith('http_requests_total'));
      expect(labelled.some((line) => UUID_PATTERN.test(line) || line.includes(RUN_ID))).toBe(false);
    });
  });
});
