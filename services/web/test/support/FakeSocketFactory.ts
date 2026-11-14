import { SocketFactory, SocketHandlers, SocketPort } from '../../src/api/SocketPort';

/** Fake WebSocket: records what the client sends and lets a test play the server. */
export class FakeSocketFactory implements SocketFactory {
  readonly sent: unknown[] = [];
  openedUrl: string | null = null;
  closed = false;
  private handlers: SocketHandlers | null = null;

  open(url: string, handlers: SocketHandlers): SocketPort {
    this.openedUrl = url;
    this.handlers = handlers;
    return {
      send: (text: string): void => {
        this.sent.push(JSON.parse(text));
      },
      close: (): void => {
        this.closed = true;
      },
    };
  }

  serverOpens(): void {
    this.handlers?.onOpen();
  }

  serverSends(frame: unknown): void {
    this.handlers?.onMessage(typeof frame === 'string' ? frame : JSON.stringify(frame));
  }

  serverCloses(): void {
    this.handlers?.onClose();
  }

  /** The server confirms every subscribe frame received so far, as the gateway does. */
  serverConfirmsSubscriptions(): void {
    for (const frame of this.sent) {
      this.serverSends({
        type: 'subscribed',
        subscription: (frame as { subscription: unknown }).subscription,
      });
    }
  }
}
