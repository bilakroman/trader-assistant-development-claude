import { ValidationError } from './errors';
import { Instrument } from './Instrument';
import { jsonObjects } from './JsonObject';
import { Timeframe } from './Timeframe';

export const CHANNELS = ['candles', 'strategy_events'] as const;
export type Channel = (typeof CHANNELS)[number];

const SUBSCRIPTION_MEMBERS = ['channel', 'instrument', 'timeframe'];

/** What a client listens to: one channel of one instrument and timeframe. */
export class Subscription {
  private constructor(
    private readonly channel: Channel,
    private readonly instrument: Instrument,
    private readonly timeframe: Timeframe,
  ) {}

  /** Throws ValidationError when the value is not a subscription of ws-message.schema.json. */
  static parse(value: unknown): Subscription {
    const object = jsonObjects.asObject(value);
    if (object === undefined) {
      throw new ValidationError('subscription must be an object');
    }
    const unknownMember = Object.keys(object).find(
      (member) => !SUBSCRIPTION_MEMBERS.includes(member),
    );
    if (unknownMember !== undefined) {
      throw new ValidationError(`subscription has an unknown member: ${unknownMember}`);
    }
    return new Subscription(
      Subscription.parseChannel(object['channel']),
      Instrument.of(object['instrument']),
      Timeframe.of(object['timeframe']),
    );
  }

  static of(channel: Channel, instrument: Instrument, timeframe: Timeframe): Subscription {
    return new Subscription(channel, instrument, timeframe);
  }

  /** Identity used by the registry: two subscriptions with the same key are the same subscription. */
  key(): string {
    return `${this.channel}:${this.instrument.code}:${this.timeframe.code}`;
  }

  toJSON(): { channel: string; instrument: string; timeframe: string } {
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
