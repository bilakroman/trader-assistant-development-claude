import Ajv2020 from 'ajv/dist/2020';
import addFormats from 'ajv-formats';
import { KafkaJS } from '@confluentinc/kafka-javascript';
import { readdirSync, readFileSync } from 'node:fs';
import { createServer, IncomingMessage, Server, ServerResponse } from 'node:http';
import type { AddressInfo } from 'node:net';
import { join } from 'node:path';
import { WebSocket } from 'ws';

const DEFAULT_CONTRACTS_DIR = '/contracts';
const SCHEMAS_DIR = 'schemas';
const WS_SCHEMA_ID = 'https://trader-assistant.local/contracts/v1/ws-message.schema.json';
const ERROR_SCHEMA_ID = 'https://trader-assistant.local/contracts/v1/error.schema.json';
const ACKS_ALL = -1;
const FRAME_TIMEOUT_MS = 20_000;
const QUIET_PERIOD_MS = 1500;

export type Frame = { readonly type: string } & Readonly<Record<string, unknown>>;

/** Validates JSON against the authoritative schemas of the mounted contract set (never a copy). */
export class ContractSchemas {
  private readonly ajv = new Ajv2020({ strict: false, allErrors: true });

  constructor(contractsDir = process.env['CONTRACTS_DIR'] ?? DEFAULT_CONTRACTS_DIR) {
    addFormats(this.ajv);
    const directory = join(contractsDir, SCHEMAS_DIR);
    for (const file of readdirSync(directory).filter((name) => name.endsWith('.schema.json'))) {
      this.ajv.addSchema(JSON.parse(readFileSync(join(directory, file), 'utf8')) as object);
    }
  }

  /** Errors of a server frame against server_message of ws-message.schema.json; empty when valid. */
  serverFrameErrors(frame: unknown): string {
    return this.errors(`${WS_SCHEMA_ID}#/$defs/server_message`, frame);
  }

  problemErrors(body: unknown): string {
    return this.errors(ERROR_SCHEMA_ID, body);
  }

  private errors(schemaRef: string, value: unknown): string {
    const validate = this.ajv.getSchema(schemaRef);
    if (validate === undefined) {
      throw new Error(`schema not found: ${schemaRef}`);
    }
    return validate(value) ? '' : this.ajv.errorsText(validate.errors);
  }
}

/** Stand-in for market-data: serves a fixed candle list and the liveness probe. */
export class StubMarketData {
  readonly requests: { url: string; correlationId: string | undefined }[] = [];
  readonly body = JSON.stringify({
    items: [
      {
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
      },
    ],
  });
  private readonly server: Server = createServer((request, response) => {
    this.answer(request, response);
  });

  async start(): Promise<string> {
    await new Promise<void>((resolve) => this.server.listen(0, '127.0.0.1', resolve));
    return `http://127.0.0.1:${String((this.server.address() as AddressInfo).port)}`;
  }

  async stop(): Promise<void> {
    await new Promise<void>((resolve) => {
      this.server.close(() => {
        resolve();
      });
      this.server.closeAllConnections();
    });
  }

  private answer(request: IncomingMessage, response: ServerResponse): void {
    const url = request.url ?? '';
    if (url.startsWith('/health/live')) {
      response.writeHead(200, { 'Content-Type': 'application/json' }).end('{"status":"ok"}');
      return;
    }
    this.requests.push({
      url,
      correlationId: request.headers['x-correlation-id'] as string | undefined,
    });
    response.writeHead(200, { 'Content-Type': 'application/json' }).end(this.body);
  }
}

/** Stub of the producers market-data and strategy-execution: writes to the real topics. */
export class StubProducers {
  private readonly producer: KafkaJS.Producer;

  constructor(bootstrap: string) {
    this.producer = new KafkaJS.Kafka({ kafkaJS: { brokers: [bootstrap] } }).producer({
      kafkaJS: { acks: ACKS_ALL, idempotent: true },
    });
  }

  connect(): Promise<void> {
    return this.producer.connect();
  }

  async disconnect(): Promise<void> {
    await this.producer.disconnect();
  }

  async candle(
    sequence: number,
    type: 'candle.updated' | 'candle.closed' = 'candle.updated',
  ): Promise<void> {
    await this.send('market.candles.v1', 'EURUSD:M1', {
      message_id: crypto.randomUUID(),
      type,
      schema_version: 1,
      produced_at: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
      producer: 'market-data',
      payload: {
        instrument: 'EURUSD',
        timeframe: 'M1',
        open_time: '2026-01-05T00:00:00Z',
        open: '1.08000',
        high: '1.08100',
        low: '1.07900',
        close: '1.08050',
        is_closed: type === 'candle.closed',
        source: 'synthetic',
        sequence,
      },
    });
  }

  async strategyEvent(sequence: number): Promise<void> {
    const runId = '0b7e3a8c-1d6e-4c0e-8f53-2a0f9c1d4e77';
    const eventId = crypto.randomUUID();
    await this.send('strategy.events.v1', runId, {
      message_id: eventId,
      type: 'strategy.event',
      schema_version: 1,
      produced_at: new Date().toISOString().replace(/\.\d+Z$/, 'Z'),
      producer: 'strategy-execution',
      payload: {
        event_id: eventId,
        run_id: runId,
        strategy_id: 'every-fifth-candle',
        sequence,
        event_time: '2026-01-05T00:04:00Z',
        type: 'MARKER',
        content: { text: String(sequence) },
        details: { instrument: 'EURUSD', timeframe: 'M1', price: '1.08050' },
      },
    });
  }

  async malformedCandle(): Promise<void> {
    await this.producer.send({
      topic: 'market.candles.v1',
      messages: [{ key: 'EURUSD:M1', value: '{"this is": "not a candle message"' }],
    });
  }

  private async send(topic: string, key: string, message: object): Promise<void> {
    await this.producer.send({ topic, messages: [{ key, value: JSON.stringify(message) }] });
  }
}

/** A WebSocket client that records every frame it receives. */
export class WsClient {
  readonly frames: Frame[] = [];
  private readonly socket: WebSocket;
  private closeCode: number | undefined;

  private constructor(socket: WebSocket) {
    this.socket = socket;
    socket.on('message', (data: Buffer) => {
      this.frames.push(JSON.parse(data.toString('utf8')) as Frame);
    });
    socket.on('close', (code: number) => {
      this.closeCode = code;
    });
  }

  static async connect(url: string): Promise<WsClient> {
    const socket = new WebSocket(url);
    const client = new WsClient(socket);
    await new Promise<void>((resolve, reject) => {
      socket.once('open', resolve);
      socket.once('error', reject);
    });
    return client;
  }

  get isOpen(): boolean {
    return this.socket.readyState === WebSocket.OPEN && this.closeCode === undefined;
  }

  sendText(text: string): void {
    this.socket.send(text);
  }

  subscribe(channel: string, action: 'subscribe' | 'unsubscribe' = 'subscribe'): void {
    this.sendText(
      JSON.stringify({ action, subscription: { channel, instrument: 'EURUSD', timeframe: 'M1' } }),
    );
  }

  /** Resolves with the first not yet consumed frame that matches; rejects after the timeout. */
  async next(matches: (frame: Frame) => boolean, timeoutMs = FRAME_TIMEOUT_MS): Promise<Frame> {
    const deadline = Date.now() + timeoutMs;
    for (;;) {
      const index = this.frames.findIndex(matches);
      const found = this.frames[index];
      if (found !== undefined) {
        this.frames.splice(0, index + 1);
        return found;
      }
      if (Date.now() > deadline) {
        throw new Error(
          `no matching frame within ${String(timeoutMs)} ms; received ${JSON.stringify(this.frames)}`,
        );
      }
      await new Promise((resolve) => setTimeout(resolve, 25));
    }
  }

  /** Frames that arrive during a quiet period; used to prove that nothing is delivered. */
  async framesDuringQuietPeriod(): Promise<Frame[]> {
    await new Promise((resolve) => setTimeout(resolve, QUIET_PERIOD_MS));
    return this.frames.splice(0);
  }

  close(): void {
    this.socket.close();
  }
}
