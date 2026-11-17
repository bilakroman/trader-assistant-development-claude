import { Subscription } from './Subscription';

/** The frame types of live messages, used as the label of ws_messages_sent_total. */
export type LiveFrameType = 'candle' | 'strategy_event' | 'run';

/** A message from Kafka ready for fan-out: where it goes and the frame to send. */
export class LiveMessage {
  /** subscription is undefined for a message that no subscription can match. */
  constructor(
    readonly subscription: Subscription | undefined,
    readonly frame: string,
    readonly type: LiveFrameType,
  ) {}
}
