import { Subscription } from './Subscription';

export type ErrorCode = 'VALIDATION_FAILED' | 'UNKNOWN_SUBSCRIPTION' | 'INTERNAL_ERROR';

/** A frame the server sends (server_message of ws-message.schema.json). */
export class ServerFrame {
  private constructor(private readonly body: object) {}

  static subscribed(subscription: Subscription): ServerFrame {
    return new ServerFrame({ type: 'subscribed', subscription });
  }

  static unsubscribed(subscription: Subscription): ServerFrame {
    return new ServerFrame({ type: 'unsubscribed', subscription });
  }

  static error(code: ErrorCode, message: string): ServerFrame {
    return new ServerFrame({ type: 'error', code, message });
  }

  serialize(): string {
    return JSON.stringify(this.body);
  }
}
