import { ValidationError } from './errors';
import { Instrument } from './Instrument';
import { jsonObjects } from './JsonObject';
import { Timeframe } from './Timeframe';

export const CHANNELS = ['candles', 'strategy_events', 'runs'] as const;
export type Channel = (typeof CHANNELS)[number];
/** The channels that are narrowed down by instrument and timeframe. */
export type InstrumentChannel = Exclude<Channel, 'runs'>;

const RUNS_CHANNEL: Channel = 'runs';
const STRATEGY_EVENTS_CHANNEL: Channel = 'strategy_events';
const SUBSCRIPTION_MEMBERS = ['channel', 'instrument', 'timeframe'];
const RUNS_MEMBERS = ['channel'];

/** What a client listens to: a channel of one instrument and timeframe, or the runs channel, which has neither. */
export class Subscription {
  private constructor(
    private readonly channel: Channel,
    private readonly instrument: Instrument | undefined,
    private readonly timeframe: Timeframe | undefined,
  ) {}

  /** Throws ValidationError when the value is not a subscription of ws-message.schema.json. */
  static parse(value: unknown): Subscription {
    const object = jsonObjects.asObject(value);
    if (object === undefined) {
      throw new ValidationError('subscription must be an object');
    }
    const channel = Subscription.parseChannel(object['channel']);
    const allowed = channel === RUNS_CHANNEL ? RUNS_MEMBERS : SUBSCRIPTION_MEMBERS;
    const unknownMember = Object.keys(object).find((member) => !allowed.includes(member));
    if (unknownMember !== undefined) {
      throw new ValidationError(`subscription has an unknown member: ${unknownMember}`);
    }
    if (channel === RUNS_CHANNEL) {
      return Subscription.runs();
    }
    return new Subscription(
      channel,
      Instrument.of(object['instrument']),
      Timeframe.of(object['timeframe']),
    );
  }

  static of(
    channel: InstrumentChannel,
    instrument: Instrument,
    timeframe: Timeframe,
  ): Subscription {
    return new Subscription(channel, instrument, timeframe);
  }

  /** What an event of an instrument is published to: strategy_events are matched by instrument only. */
  static eventsOf(instrument: Instrument): Subscription {
    return new Subscription('strategy_events', instrument, undefined);
  }

  static runs(): Subscription {
    return new Subscription(RUNS_CHANNEL, undefined, undefined);
  }

  /** Identity used by the registry: two subscriptions with the same key are the same subscription. */
  key(): string {
    return [this.channel, this.instrument?.code, this.timeframe?.code]
      .filter((part) => part !== undefined)
      .join(':');
  }

  /** True when a message published to `published` is delivered to this subscription. */
  receives(published: Subscription): boolean {
    return this.deliveryKey() === published.deliveryKey();
  }

  /** The key messages are matched by; strategy_events ignore the timeframe of the subscription. */
  deliveryKey(): string {
    if (this.channel === STRATEGY_EVENTS_CHANNEL) {
      return [this.channel, this.instrument?.code].join(':');
    }
    return this.key();
  }

  toJSON(): { channel: string; instrument?: string; timeframe?: string } {
    if (this.instrument === undefined || this.timeframe === undefined) {
      return { channel: this.channel };
    }
    return {
      channel: this.channel,
      instrument: this.instrument.code,
      timeframe: this.timeframe.code,
    };
  }

  private static parseChannel(value: unknown): Channel {
    const channel = CHANNELS.find((candidate) => candidate === value);
    if (channel === undefined) {
      throw new ValidationError(`channel must be one of ${CHANNELS.join(', ')}`);
    }
    return channel;
  }
}
