import { Subscription } from './Subscription';

export type ErrorCode = 'VALIDATION_FAILED' | 'UNKNOWN_SUBSCRIPTION' | 'INTERNAL_ERROR';
export type ServerFrameType = 'subscribed' | 'unsubscribed' | 'error';

/** A frame the server sends in answer to a client frame (server_message of ws-message.schema.json). */
export class ServerFrame {
  private constructor(
    readonly type: ServerFrameType,
    private readonly body: object,
  ) {}

  static subscribed(subscription: Subscription): ServerFrame {
    return new ServerFrame('subscribed', { type: 'subscribed', subscription });
  }

  static unsubscribed(subscription: Subscription): ServerFrame {
    return new ServerFrame('unsubscribed', { type: 'unsubscribed', subscription });
  }

  static error(code: ErrorCode, message: string): ServerFrame {
    return new ServerFrame('error', { type: 'error', code, message });
  }

  serialize(): string {
    return JSON.stringify(this.body);
  }
}
