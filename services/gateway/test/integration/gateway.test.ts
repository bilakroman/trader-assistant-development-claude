import 'reflect-metadata';
import type { INestApplication } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import { randomUUID } from 'node:crypto';
import type { Server } from 'node:http';
import type { AddressInfo } from 'node:net';
import { AppModule } from '../../src/entrypoints/AppModule';
import { ContractSchemas, Frame, StubMarketData, StubProducers, WsClient } from './support';

const DEFAULT_BOOTSTRAP = 'kafka:9092';
const READY_TIMEOUT_MS = 60_000;
const PROBE_INTERVAL_MS = 500;
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

const isType =
  (type: string) =>
  (frame: Frame): boolean =>
    frame.type === type;
const sequenceOf =
  (sequence: number) =>
  (frame: Frame): boolean =>
    (frame['payload'] as { sequence?: number } | undefined)?.sequence === sequence;

describe('gateway against a stub market-data and stub Kafka producers', () => {
  const bootstrap = process.env['KAFKA_BOOTSTRAP'] ?? DEFAULT_BOOTSTRAP;
  const schemas = new ContractSchemas();
  const marketData = new StubMarketData();
  const producers = new StubProducers(bootstrap);
  const logLines: Record<string, unknown>[] = [];
  const clients: WsClient[] = [];
  let app: INestApplication;
  let httpUrl: string;
  let wsUrl: string;
  let control: WsClient;
  let nextSequence = 1000;
  let marketDataStopped = false;

  const connect = async (): Promise<WsClient> => {
    const client = await WsClient.connect(wsUrl);
    clients.push(client);
    return client;
  };
  const sequence = (): number => {
    nextSequence += 1;
    return nextSequence;
  };

  /** Publishes probes until the control connection sees one: the consumers then deliver from the latest offset. */
  const warmUp = async (channel: 'candles' | 'strategy_events'): Promise<void> => {
    const deadline = Date.now() + READY_TIMEOUT_MS;
    const type = channel === 'candles' ? 'candle' : 'strategy_event';
    while (Date.now() < deadline) {
      await (channel === 'candles'
        ? producers.candle(sequence())
        : producers.strategyEvent(sequence()));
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
    const marketDataUrl = await marketData.start();
    await producers.connect();
    app = await NestFactory.create(
      AppModule.register({
        environment: {
          KAFKA_BOOTSTRAP: bootstrap,
          MARKET_DATA_URL: marketDataUrl,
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
      await new Promise((resolve) => setTimeout(resolve, PROBE_INTERVAL_MS));
    }
    control = await connect();
    control.subscribe('candles');
    control.subscribe('strategy_events');
    await control.next(isType('subscribed'));
    await control.next(isType('subscribed'));
    await warmUp('candles');
    await warmUp('strategy_events');
  }, 2 * READY_TIMEOUT_MS);

  afterAll(async () => {
    clients.forEach((client) => {
      client.close();
    });
    await app.close();
    await producers.disconnect();
    if (!marketDataStopped) {
      await marketData.stop();
    }
  });

  describe('REST', () => {
    it('NC-I1-01: a request without instrument is a 400 problem+json VALIDATION_FAILED', async () => {
      const response = await fetch(`${httpUrl}/api/v1/candles?timeframe=M1`);
      const body: unknown = await response.json();

      expect(response.status).toBe(400);
      expect(response.headers.get('content-type')).toContain('application/problem+json');
      expect(body).toMatchObject({ code: 'VALIDATION_FAILED', retryable: false });
      expect(schemas.problemErrors(body)).toBe('');
    });

    it('forwards a valid query with the correlation id and returns the upstream body unchanged', async () => {
      const correlationId = randomUUID();

      const response = await fetch(
        `${httpUrl}/api/v1/candles?instrument=EURUSD&timeframe=M1&limit=5`,
        {
          headers: { 'X-Correlation-Id': correlationId },
        },
      );

      expect(response.status).toBe(200);
      expect(await response.text()).toBe(marketData.body);
      expect(response.headers.get('x-correlation-id')).toBe(correlationId);
      expect(marketData.requests.at(-1)).toEqual({
        url: '/api/v1/candles?instrument=EURUSD&timeframe=M1&limit=5',
        correlationId,
      });
      expect(logLines.some((line) => line['correlation_id'] === correlationId)).toBe(true);
    });

    it('generates a correlation id when the request has none', async () => {
      const response = await fetch(`${httpUrl}/api/v1/candles?instrument=EURUSD&timeframe=M1`);

      const generated = response.headers.get('x-correlation-id') ?? '';
      expect(generated).toMatch(UUID_PATTERN);
      expect(marketData.requests.at(-1)?.correlationId).toBe(generated);
    });

    it('reports readiness with both checks', async () => {
      const response = await fetch(`${httpUrl}/health/ready`);

      expect(response.status).toBe(200);
      expect(await response.json()).toEqual({
        status: 'ok',
        checks: { kafka_consumers: 'ok', market_data: 'ok' },
      });
    });
  });

  describe('WebSocket', () => {
    it('delivers candle and strategy event frames valid against the schema after subscribing', async () => {
      const client = await connect();
      client.subscribe('candles');
      client.subscribe('strategy_events');
      const subscribed = [
        await client.next(isType('subscribed')),
        await client.next(isType('subscribed')),
      ];

      const candleSequence = sequence();
      const eventSequence = sequence();
      await producers.candle(candleSequence);
      await producers.candle(candleSequence + 1000, 'candle.closed');
      await producers.strategyEvent(eventSequence);
      const candle = await client.next(sequenceOf(candleSequence));
      const closed = await client.next(sequenceOf(candleSequence + 1000));
      const event = await client.next(isType('strategy_event'));

      for (const frame of [...subscribed, candle, closed, event]) {
        expect(schemas.serverFrameErrors(frame)).toBe('');
      }
      expect(candle.type).toBe('candle');
      expect(event['payload']).toMatchObject({ type: 'MARKER', sequence: eventSequence });
    });

    it('stops the flow after unsubscribe', async () => {
      const client = await connect();
      client.subscribe('candles');
      await client.next(isType('subscribed'));
      client.subscribe('candles', 'unsubscribe');
      const answer = await client.next(isType('unsubscribed'));

      const stopped = sequence();
      await producers.candle(stopped);
      await control.next(sequenceOf(stopped));
      client.subscribe('candles');
      await client.next(isType('subscribed'));
      const resumed = sequence();
      await producers.candle(resumed);

      expect(schemas.serverFrameErrors(answer)).toBe('');
      expect((await client.next(isType('candle')))['payload']).toMatchObject({ sequence: resumed });
    });

    it('does not deliver messages published before the subscription', async () => {
      const before = sequence();
      await producers.candle(before);
      await control.next(sequenceOf(before));
      await producers.strategyEvent(before);
      await control.next(isType('strategy_event'));

      const client = await connect();
      client.subscribe('candles');
      client.subscribe('strategy_events');
      await client.next(isType('subscribed'));
      await client.next(isType('subscribed'));

      expect(await client.framesDuringQuietPeriod()).toEqual([]);
    });

    it('NC-I1-04: an invalid frame is answered with an error frame and the connection stays open', async () => {
      const client = await connect();

      client.sendText('this is not json');
      client.sendText(
        JSON.stringify({ action: 'subscribe', subscription: { channel: 'candles' } }),
      );
      const first = await client.next(isType('error'));
      const second = await client.next(isType('error'));
      client.subscribe('candles');
      const subscribed = await client.next(isType('subscribed'));

      expect(client.isOpen).toBe(true);
      expect(first).toMatchObject({ code: 'VALIDATION_FAILED' });
      for (const frame of [first, second, subscribed]) {
        expect(schemas.serverFrameErrors(frame)).toBe('');
      }
    });

    it('answers unsubscribe of an unknown subscription with UNKNOWN_SUBSCRIPTION', async () => {
      const client = await connect();

      client.subscribe('strategy_events', 'unsubscribe');
      const answer = await client.next(isType('error'));

      expect(answer).toMatchObject({ code: 'UNKNOWN_SUBSCRIPTION' });
      expect(schemas.serverFrameErrors(answer)).toBe('');
    });
  });

  describe('Kafka consumer', () => {
    it('NC-I1-03: logs a malformed message with topic, partition and offset, skips it and delivers the next candle', async () => {
      const client = await connect();
      client.subscribe('candles');
      await client.next(isType('subscribed'));

      await producers.malformedCandle();
      const valid = sequence();
      await producers.candle(valid);

      expect((await client.next(isType('candle')))['payload']).toMatchObject({ sequence: valid });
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

  describe('upstream failure', () => {
    it('NC-I1-02: a stopped market-data gives 502 UPSTREAM_UNAVAILABLE and the gateway stays alive', async () => {
      await marketData.stop();
      marketDataStopped = true;

      const response = await fetch(`${httpUrl}/api/v1/candles?instrument=EURUSD&timeframe=M1`);
      const body: unknown = await response.json();
      const live = await fetch(`${httpUrl}/health/live`);
      const ready = await fetch(`${httpUrl}/health/ready`);

      expect(response.status).toBe(502);
      expect(response.headers.get('content-type')).toContain('application/problem+json');
      expect(body).toMatchObject({ code: 'UPSTREAM_UNAVAILABLE', retryable: true });
      expect(schemas.problemErrors(body)).toBe('');
      expect(live.status).toBe(200);
      expect(ready.status).toBe(503);
    });
  });
});
