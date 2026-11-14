import { Subscription } from './Subscription';

/** A message from Kafka ready for fan-out: where it goes and the frame to send. */
export class LiveMessage {
  /** subscription is undefined for a message that no subscription can match. */
  constructor(
    readonly subscription: Subscription | undefined,
    readonly frame: string,
  ) {}
}
