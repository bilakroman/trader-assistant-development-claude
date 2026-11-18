import { SocketFactory, SocketHandlers, SocketPort } from '../../src/api/SocketPort';

/** One fake connection: records what the client sends and lets a test play the server. */
export class FakeSocket {
  readonly sent: { action: string; subscription: unknown }[] = [];
  closed = false;
  private answered = 0;

  constructor(
    readonly url: string,
    private readonly handlers: SocketHandlers,
  ) {}

  port(): SocketPort {
    return {
      send: (text: string): void => {
        this.sent.push(JSON.parse(text) as { action: string; subscription: unknown });
      },
      close: (): void => {
        this.closed = true;
      },
    };
  }

  serverOpens(): void {
    this.handlers.onOpen();
  }

  serverSends(frame: unknown): void {
    this.handlers.onMessage(typeof frame === 'string' ? frame : JSON.stringify(frame));
  }

  serverCloses(code: number): void {
    this.handlers.onClose(code);
  }

  /** The server answers every request received so far that it has not answered, as the gateway does. */
  serverAnswersRequests(): void {
    for (const request of this.sent.slice(this.answered)) {
      this.serverSends({
        type: request.action === 'subscribe' ? 'subscribed' : 'unsubscribed',
        subscription: request.subscription,
      });
    }
    this.answered = this.sent.length;
  }
}

/** Fake WebSocket factory; every reconnection creates a new FakeSocket. */
export class FakeSocketFactory implements SocketFactory {
  readonly sockets: FakeSocket[] = [];

  open(url: string, handlers: SocketHandlers): SocketPort {
    const socket = new FakeSocket(url, handlers);
    this.sockets.push(socket);
    return socket.port();
  }

  get openedUrl(): string | null {
    return this.sockets[0]?.url ?? null;
  }

  get attempts(): number {
    return this.sockets.length;
  }

  get latest(): FakeSocket {
    const socket = this.sockets.at(-1);
    if (socket === undefined) {
      throw new Error('no socket was opened');
    }
    return socket;
  }

  get sent(): { action: string; subscription: unknown }[] {
    return this.latest.sent;
  }

  get closed(): boolean {
    return this.latest.closed;
  }

  serverOpens(): void {
    this.latest.serverOpens();
  }

  serverSends(frame: unknown): void {
    this.latest.serverSends(frame);
  }

  serverCloses(code = 1006): void {
    this.latest.serverCloses(code);
  }

  serverConfirmsSubscriptions(): void {
    this.latest.serverAnswersRequests();
  }
}
