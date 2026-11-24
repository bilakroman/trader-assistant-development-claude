import { MalformedMessageError, ValidationError } from './errors';
import { Instrument } from './Instrument';
import { JsonObject, jsonObjects } from './JsonObject';
import { LiveMessage } from './LiveMessage';
import { RunVersions } from './RunVersions';
import { Subscription } from './Subscription';
import { Timeframe } from './Timeframe';
import { Timestamp } from './Timestamp';

const DECIMAL_PATTERN = /^-?[0-9]+(\.[0-9]+)?$/;
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const SUPPORTED_SCHEMA_VERSION = 1;
const CANDLE_SOURCES = ['synthetic', 'provider', 'histdata'];
const CANDLE_DECIMALS = ['open', 'high', 'low', 'close'];
const MAX_TEXT_LENGTH = 500;
const STRATEGY_ID_PATTERN = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const RUN_MODES = ['live', 'historical'];
const RUN_STATES = [
  'created',
  'starting',
  'running',
  'waiting_for_data',
  'stopping',
  'stopped',
  'completed',
  'failed',
  'unknown',
];
const RUN_STATE_REASONS = [
  'user_request',
  'shutdown',
  'executor_restarted',
  'process_exited',
  'data_rewound',
  'start_timeout',
  'start_rejected',
];
const RUN_TIMESTAMPS = ['created_at', 'updated_at'];
const OPTIONAL_RUN_TIMESTAMPS = ['started_at', 'stopped_at'];

/** A parser of one Kafka topic's message values. */
export interface MessageParser {
  /** Throws MalformedMessageError when the value does not match the message schema. */
  parse(value: string): LiveMessage;
}

abstract class EnvelopeParser implements MessageParser {
  protected constructor(
    private readonly producer: string,
    private readonly messageTypes: readonly string[],
  ) {}

  parse(value: string): LiveMessage {
    const envelope = jsonObjects.parse(value);
    if (envelope === undefined) {
      throw new MalformedMessageError('message is not a JSON object');
    }
    if (
      envelope['schema_version'] !== SUPPORTED_SCHEMA_VERSION ||
      envelope['producer'] !== this.producer
    ) {
      throw new MalformedMessageError('unsupported schema_version or producer');
    }
    const type = envelope['type'];
    if (typeof type !== 'string' || !this.messageTypes.includes(type)) {
      throw new MalformedMessageError('unknown message type');
    }
    const payload = jsonObjects.asObject(envelope['payload']);
    if (payload === undefined) {
      throw new MalformedMessageError('payload must be an object');
    }
    try {
      return this.toLiveMessage(type, payload);
    } catch (error) {
      if (error instanceof ValidationError) {
        throw new MalformedMessageError(error.message);
      }
      throw error;
    }
  }

  /** May throw ValidationError; the template method reports it as malformed. */
  protected abstract toLiveMessage(type: string, payload: JsonObject): LiveMessage;
}

/** Messages of market.candles.v1 (candle-message.schema.json). */
export class CandleMessageParser extends EnvelopeParser {
  constructor() {
    super('market-data', ['candle.updated', 'candle.closed']);
  }

  protected toLiveMessage(type: string, payload: JsonObject): LiveMessage {
    const instrument = Instrument.of(payload['instrument']);
    const timeframe = Timeframe.of(payload['timeframe']);
    Timestamp.of(payload['open_time'], 'open_time');
    for (const member of CANDLE_DECIMALS) {
      const price = payload[member];
      if (typeof price !== 'string' || !DECIMAL_PATTERN.test(price)) {
        throw new ValidationError(`${member} must be a decimal string`);
      }
    }
    if (payload['is_closed'] !== (type === 'candle.closed')) {
      throw new ValidationError('is_closed does not match the message type');
    }
    if (typeof payload['source'] !== 'string' || !CANDLE_SOURCES.includes(payload['source'])) {
      throw new ValidationError('source must be synthetic, provider or histdata');
    }
    const sequence = payload['sequence'];
    if (typeof sequence !== 'number' || !Number.isInteger(sequence) || sequence < 1) {
      throw new ValidationError('sequence must be an integer >= 1');
    }
    return new LiveMessage(
      Subscription.of('candles', instrument, timeframe),
      JSON.stringify({ type: 'candle', payload }),
      'candle',
    );
  }
}

/** Messages of strategy.events.v1 (strategy-event-message.schema.json). */
export class StrategyEventMessageParser extends EnvelopeParser {
  constructor() {
    super('strategy-execution', ['strategy.event']);
  }

  /** The event type is not checked: an unknown type is kept and passed on (contracts/README.md rule 5). */
  protected toLiveMessage(_type: string, payload: JsonObject): LiveMessage {
    this.requireUuid(payload['event_id'], 'event_id');
    this.requireUuid(payload['run_id'], 'run_id');
    Timestamp.of(payload['event_time'], 'event_time');
    const sequence = payload['sequence'];
    if (typeof sequence !== 'number' || !Number.isInteger(sequence) || sequence < 1) {
      throw new ValidationError('sequence must be an integer >= 1');
    }
    if (typeof payload['strategy_id'] !== 'string' || typeof payload['type'] !== 'string') {
      throw new ValidationError('strategy_id and type must be strings');
    }
    const content = jsonObjects.asObject(payload['content']);
    if (typeof content?.['text'] !== 'string' || content['text'].length > MAX_TEXT_LENGTH) {
      throw new ValidationError('content.text must be a string of at most 500 characters');
    }
    return new LiveMessage(
      this.routeOf(payload),
      JSON.stringify({ type: 'strategy_event', payload }),
      'strategy_event',
    );
  }

  /** Events are matched by details.instrument and details.timeframe. */
  private routeOf(payload: JsonObject): Subscription | undefined {
    const details = jsonObjects.asObject(payload['details']);
    if (details === undefined) {
      return undefined;
    }
    try {
      return Subscription.of(
        'strategy_events',
        Instrument.of(details['instrument']),
        Timeframe.of(details['timeframe']),
      );
    } catch (error) {
      if (error instanceof ValidationError) {
        return undefined;
      }
      throw error;
    }
  }

  private requireUuid(value: unknown, name: string): void {
    if (typeof value !== 'string' || !UUID_PATTERN.test(value)) {
      throw new ValidationError(`${name} must be a UUID`);
    }
  }
}

/** Messages of strategy.runs.v1 (run-message.schema.json); an older or repeated state_version is dropped. */
export class RunMessageParser extends EnvelopeParser {
  constructor(private readonly versions: RunVersions) {
    super('strategy-management', ['run.state_changed']);
  }

  /** A stale version yields a message without a subscription, which fan-out ignores. */
  protected toLiveMessage(_type: string, payload: JsonObject): LiveMessage {
    const runId = payload['run_id'];
    if (typeof runId !== 'string' || !UUID_PATTERN.test(runId)) {
      throw new ValidationError('run_id must be a UUID');
    }
    this.requireText(payload['strategy_id'], 'strategy_id', STRATEGY_ID_PATTERN);
    Instrument.of(payload['instrument']);
    Timeframe.of(payload['timeframe']);
    this.requireOneOf(payload['mode'], 'mode', RUN_MODES);
    this.requireOneOf(payload['state'], 'state', RUN_STATES);
    if (payload['state_reason'] !== undefined) {
      this.requireOneOf(payload['state_reason'], 'state_reason', RUN_STATE_REASONS);
    }
    for (const member of RUN_TIMESTAMPS) {
      Timestamp.of(payload[member], member);
    }
    for (const member of OPTIONAL_RUN_TIMESTAMPS) {
      if (payload[member] !== undefined) {
        Timestamp.of(payload[member], member);
      }
    }
    const version = payload['state_version'];
    if (typeof version !== 'number' || !Number.isInteger(version) || version < 1) {
      throw new ValidationError('state_version must be an integer >= 1');
    }
    const subscription = this.versions.accept(runId, version) ? Subscription.runs() : undefined;
    return new LiveMessage(subscription, JSON.stringify({ type: 'run', payload }), 'run');
  }

  private requireText(value: unknown, name: string, pattern: RegExp): void {
    if (typeof value !== 'string' || !pattern.test(value)) {
      throw new ValidationError(`${name} has an invalid format`);
    }
  }

  private requireOneOf(value: unknown, name: string, allowed: readonly string[]): void {
    if (typeof value !== 'string' || !allowed.includes(value)) {
      throw new ValidationError(`${name} must be one of ${allowed.join(', ')}`);
    }
  }
}
