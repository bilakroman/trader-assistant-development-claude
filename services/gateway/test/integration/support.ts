import Ajv2020 from 'ajv/dist/2020';
import addFormats from 'ajv-formats';
import { KafkaJS } from '@confluentinc/kafka-javascript';
import { readdirSync, readFileSync } from 'node:fs';
import { createServer, IncomingMessage, Server, ServerResponse } from 'node:http';
import type { AddressInfo } from 'node:net';
import { join } from 'node:path';
import { parse as parseYaml } from 'yaml';
import { WebSocket } from 'ws';

const DEFAULT_CONTRACTS_DIR = '/contracts';
const DEFAULT_SECRETS_DIR = '/run/secrets';
const OPENAPI_DIR = 'openapi';
const SCHEMAS_DIR = 'schemas';
const WS_SCHEMA_ID = 'https://trader-assistant.local/contracts/v1/ws-message.schema.json';
const ERROR_SCHEMA_ID = 'https://trader-assistant.local/contracts/v1/error.schema.json';
const ACKS_ALL = -1;
const FRAME_TIMEOUT_MS = 20_000;
const QUIET_PERIOD_MS = 1500;

/** Secret files of the compose stack, mounted read-only at /run/secrets. */
export class SecretFiles {
  directory(): string {
    return process.env['SECRETS_DIR'] ?? DEFAULT_SECRETS_DIR;
  }

  pathOf(name: string): string {
    return join(this.directory(), name);
  }

  read(name: string): string {
    return readFileSync(this.pathOf(name), 'utf8').trim();
  }
}

export const secrets = new SecretFiles();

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

interface OpenApiOperation {
  readonly parameters?: readonly {
    $ref?: string;
    name?: string;
    in?: string;
    required?: boolean;
  }[];
  readonly requestBody?: { content: Record<string, { schema: object }> };
  readonly responses: Record<string, object>;
}

/** An OpenAPI 3.1 document of the contract set: finds operations and validates bodies against its schemas. */
export class OpenApiDocument {
  private static counter = 0;
  private readonly ajv = new Ajv2020({ strict: false, allErrors: true });
  private readonly id: string;
  private readonly document: { paths: Record<string, Record<string, OpenApiOperation>> };

  constructor(file: string, contractsDir = process.env['CONTRACTS_DIR'] ?? DEFAULT_CONTRACTS_DIR) {
    addFormats(this.ajv);
    OpenApiDocument.counter += 1;
    this.id = `urn:openapi:${String(OpenApiDocument.counter)}`;
    this.document = parseYaml(readFileSync(join(contractsDir, OPENAPI_DIR, file), 'utf8')) as {
      paths: Record<string, Record<string, OpenApiOperation>>;
    };
    this.ajv.addSchema(this.document, this.id);
  }

  /** The paths of the document with every path parameter replaced by a sample value. */
  concretePaths(sample: string): { method: string; path: string }[] {
    return Object.entries(this.document.paths).flatMap(([template, operations]) =>
      Object.keys(operations).map((method) => ({
        method: method.toUpperCase(),
        path: template.replace(/\{[^}]+\}/g, sample),
      })),
    );
  }

  /** Describes what is wrong with a request, or an empty string when it matches the document. */
  requestErrors(method: string, path: string, query: URLSearchParams, body: unknown): string {
    const found = this.find(method, path);
    if (found === undefined) {
      return `${method} ${path} is not in the document`;
    }
    const declared = (found.parameters ?? []).map((parameter) => this.resolve(parameter));
    const errors: string[] = [];
    for (const name of query.keys()) {
      if (
        !declared.some((parameter) => parameter['in'] === 'query' && parameter['name'] === name)
      ) {
        errors.push(`undeclared query parameter ${name}`);
      }
    }
    for (const parameter of declared) {
      if (
        parameter['in'] === 'query' &&
        parameter['required'] === true &&
        !query.has(parameter['name'] as string)
      ) {
        errors.push(`missing query parameter ${String(parameter['name'])}`);
      }
    }
    const schema = found.requestBody?.content['application/json']?.schema;
    if (schema !== undefined) {
      errors.push(this.validate(schema, body));
    }
    return errors.filter((error) => error !== '').join('; ');
  }

  /** Describes what is wrong with a response, or an empty string when status and body match the document. */
  responseErrors(method: string, path: string, status: number, body: unknown): string {
    const found = this.find(method, path);
    if (found === undefined) {
      return `${method} ${path} is not in the document`;
    }
    const declared = found.responses[String(status)];
    if (declared === undefined) {
      return `status ${String(status)} of ${method} ${path} is not documented`;
    }
    const content = (this.resolve(declared)['content'] ?? {}) as Record<string, { schema: object }>;
    const schema = Object.values(content)[0]?.schema;
    return schema === undefined ? '' : this.validate(schema, body);
  }

  private find(method: string, path: string): OpenApiOperation | undefined {
    for (const [template, operations] of Object.entries(this.document.paths)) {
      const pattern = new RegExp(`^${template.replace(/\{[^}]+\}/g, '[^/]+')}$`);
      const operation = operations[method.toLowerCase()];
      if (pattern.test(path) && operation !== undefined) {
        return operation;
      }
    }
    return undefined;
  }

  private resolve(value: object): Record<string, unknown> {
    const reference = (value as { $ref?: string }).$ref;
    if (reference === undefined) {
      return value as Record<string, unknown>;
    }
    let target: unknown = this.document;
    for (const part of reference.replace(/^#\//, '').split('/')) {
      target = (target as Record<string, unknown>)[part];
    }
    return this.resolve(target as object);
  }

  private validate(schema: object, value: unknown): string {
    const reference = (schema as { $ref?: string }).$ref;
    const validate = this.ajv.compile(
      reference === undefined ? schema : { $ref: `${this.id}${reference}` },
    );
    return validate(value) ? '' : this.ajv.errorsText(validate.errors);
  }
}

export interface StubAnswer {
  readonly status: number;
  readonly body?: unknown;
  readonly contentType?: string;
}

export interface StubCall {
  readonly method: string;
  readonly url: string;
  readonly correlationId: string | undefined;
  readonly body: unknown;
}

/**
 * An internal service played by a test: it accepts only requests its OpenAPI document describes and sends only
 * answers the document describes; every deviation is kept in `violations` and answered 599.
 */
export class StubService {
  readonly calls: StubCall[] = [];
  readonly violations: string[] = [];
  private readonly server: Server = createServer((request, response) => {
    void this.answer(request, response);
  });

  constructor(
    private readonly document: OpenApiDocument,
    private handler: (call: StubCall) => StubAnswer,
  ) {}

  respondWith(handler: (call: StubCall) => StubAnswer): void {
    this.handler = handler;
  }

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

  private async answer(request: IncomingMessage, response: ServerResponse): Promise<void> {
    const url = new URL(request.url ?? '/', 'http://stub');
    if (url.pathname.startsWith('/health/')) {
      response.writeHead(200, { 'Content-Type': 'application/json' }).end('{"status":"ok"}');
      return;
    }
    const chunks: Buffer[] = [];
    for await (const chunk of request) {
      chunks.push(chunk as Buffer);
    }
    const text = Buffer.concat(chunks).toString('utf8');
    const body: unknown = text === '' ? undefined : JSON.parse(text);
    const call: StubCall = {
      method: request.method ?? '',
      url: `${url.pathname}${url.search}`,
      correlationId: request.headers['x-correlation-id'] as string | undefined,
      body,
    };
    this.calls.push(call);
    const requestErrors = this.document.requestErrors(
      call.method,
      url.pathname,
      url.searchParams,
      body,
    );
    const answer = this.handler(call);
    const responseErrors = this.document.responseErrors(
      call.method,
      url.pathname,
      answer.status,
      answer.body,
    );
    if (requestErrors !== '' || responseErrors !== '') {
      this.violations.push(`${call.method} ${call.url}: ${requestErrors} ${responseErrors}`.trim());
      response.writeHead(599).end();
      return;
    }
    response
      .writeHead(answer.status, {
        'Content-Type':
          answer.contentType ??
          (answer.status >= 400 ? 'application/problem+json' : 'application/json'),
      })
      .end(answer.body === undefined ? undefined : JSON.stringify(answer.body));
  }
}

const KAFKA_MECHANISM = 'scram-sha-512';

/** Stub of the producers market-data, strategy-execution and strategy-management: write to the real topics with their own accounts. */
export class StubProducers {
  private readonly candleProducer: KafkaJS.Producer;
  private readonly eventProducer: KafkaJS.Producer;
  private readonly runProducer: KafkaJS.Producer;

  constructor(bootstrap: string) {
    this.candleProducer = StubProducers.producerOf(
      bootstrap,
      'market-data',
      'kafka_market_data_password',
    );
    this.eventProducer = StubProducers.producerOf(
      bootstrap,
      'strategy-execution',
      'kafka_strategy_execution_password',
    );
    this.runProducer = StubProducers.producerOf(
      bootstrap,
      'strategy-management',
      'kafka_strategy_management_password',
    );
  }

  /** Idempotent, acks=all and no compression: the broker cannot load native codec libraries. */
  private static producerOf(bootstrap: string, username: string, secret: string): KafkaJS.Producer {
    return new KafkaJS.Kafka({
      kafkaJS: {
        brokers: [bootstrap],
        sasl: { mechanism: KAFKA_MECHANISM, username, password: secrets.read(secret) },
      },
    }).producer({ kafkaJS: { acks: ACKS_ALL, idempotent: true } });
  }

  async connect(): Promise<void> {
    await Promise.all([
      this.candleProducer.connect(),
      this.eventProducer.connect(),
      this.runProducer.connect(),
    ]);
  }

  async disconnect(): Promise<void> {
    await Promise.all([
      this.candleProducer.disconnect(),
      this.eventProducer.disconnect(),
      this.runProducer.disconnect(),
    ]);
  }

  async candle(
    sequence: number,
    type: 'candle.updated' | 'candle.closed' = 'candle.updated',
  ): Promise<void> {
    await this.send(this.candleProducer, 'market.candles.v1', 'EURUSD:M1', {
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
    await this.send(this.eventProducer, 'strategy.events.v1', runId, {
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

  /** A state change of a run; the caller chooses the version. */
  async runState(runId: string, stateVersion: number, state: string): Promise<void> {
    const now = new Date().toISOString().replace(/\.\d+Z$/, 'Z');
    await this.send(this.runProducer, 'strategy.runs.v1', runId, {
      message_id: crypto.randomUUID(),
      type: 'run.state_changed',
      schema_version: 1,
      produced_at: now,
      producer: 'strategy-management',
      payload: {
        run_id: runId,
        strategy_id: 'every-fifth-candle',
        instrument: 'EURUSD',
        timeframe: 'M5',
        mode: 'live',
        state,
        state_version: stateVersion,
        created_at: now,
        updated_at: now,
      },
    });
  }

  async malformedCandle(): Promise<void> {
    await this.candleProducer.send({
      topic: 'market.candles.v1',
      messages: [{ key: 'EURUSD:M1', value: '{"this is": "not a candle message"' }],
    });
  }

  private async send(
    producer: KafkaJS.Producer,
    topic: string,
    key: string,
    message: object,
  ): Promise<void> {
    await producer.send({ topic, messages: [{ key, value: JSON.stringify(message) }] });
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

  static async connect(url: string, cookie?: string): Promise<WsClient> {
    const socket = new WebSocket(url, { headers: cookie === undefined ? {} : { Cookie: cookie } });
    const client = new WsClient(socket);
    await new Promise<void>((resolve, reject) => {
      socket.once('open', resolve);
      socket.once('error', reject);
    });
    return client;
  }

  /** Opens a handshake that the gateway is expected to refuse; resolves with the HTTP answer. */
  static refusal(
    url: string,
    cookie?: string,
  ): Promise<{ status: number; contentType: string; body: unknown }> {
    return new Promise((resolve, reject) => {
      const socket = new WebSocket(url, {
        headers: cookie === undefined ? {} : { Cookie: cookie },
      });
      socket.once('open', () => {
        socket.close();
        reject(new Error('the handshake was accepted'));
      });
      socket.once('error', () => undefined);
      socket.once('unexpected-response', (_request, response) => {
        const chunks: Buffer[] = [];
        response.on('data', (chunk: Buffer) => chunks.push(chunk));
        response.on('end', () => {
          resolve({
            status: response.statusCode ?? 0,
            contentType: String(response.headers['content-type']),
            body: JSON.parse(Buffer.concat(chunks).toString('utf8')) as unknown,
          });
        });
      });
    });
  }

  get closedWith(): number | undefined {
    return this.closeCode;
  }

  /** Resolves with the close code once the socket has closed; rejects after the timeout. */
  async closed(timeoutMs = FRAME_TIMEOUT_MS): Promise<number> {
    const deadline = Date.now() + timeoutMs;
    while (this.closeCode === undefined) {
      if (Date.now() > deadline) {
        throw new Error('the connection did not close');
      }
      await new Promise((resolve) => setTimeout(resolve, 25));
    }
    return this.closeCode;
  }

  get isOpen(): boolean {
    return this.socket.readyState === WebSocket.OPEN && this.closeCode === undefined;
  }

  sendText(text: string): void {
    this.socket.send(text);
  }

  subscribe(channel: string, action: 'subscribe' | 'unsubscribe' = 'subscribe'): void {
    const subscription =
      channel === 'runs' ? { channel } : { channel, instrument: 'EURUSD', timeframe: 'M1' };
    this.sendText(JSON.stringify({ action, subscription }));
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

  /**
   * Resolves with one not yet consumed frame for each predicate, in predicate order, whatever order the frames
   * arrived in; consumes everything up to the last of them. Rejects after the timeout.
   */
  async nextAll(
    predicates: ReadonlyArray<(frame: Frame) => boolean>,
    timeoutMs = FRAME_TIMEOUT_MS,
  ): Promise<Frame[]> {
    const deadline = Date.now() + timeoutMs;
    for (;;) {
      const indexes: number[] = [];
      for (const matches of predicates) {
        indexes.push(
          this.frames.findIndex((frame, index) => matches(frame) && !indexes.includes(index)),
        );
      }
      if (indexes.every((index) => index >= 0)) {
        const found = indexes.map((index) => this.frames[index] as Frame);
        this.frames.splice(0, Math.max(...indexes) + 1);
        return found;
      }
      if (Date.now() > deadline) {
        throw new Error(
          `no matching frames within ${String(timeoutMs)} ms; received ${JSON.stringify(this.frames)}`,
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
