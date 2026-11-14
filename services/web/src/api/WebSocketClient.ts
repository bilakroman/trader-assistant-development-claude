import { SocketFactory, SocketPort } from './SocketPort';
import { ServerMessage, ServerMessageParser, Subscription } from './ServerMessage';

export interface SocketListener {
  onOpen(): void;
  onClose(): void;
  onMessage(message: ServerMessage): void;
  onInvalidFrame(reason: string): void;
}

/** Client of the gateway WebSocket (contracts/ws-protocol.md). No reconnection in iteration 1. */
export class WebSocketClient {
  private socket: SocketPort | null = null;

  constructor(
    private readonly factory: SocketFactory,
    private readonly url: string,
    private readonly parser: ServerMessageParser,
  ) {}

  connect(listener: SocketListener): void {
    this.socket = this.factory.open(this.url, {
      onOpen: () => {
        listener.onOpen();
      },
      onClose: () => {
        listener.onClose();
      },
      onMessage: (text: string) => {
        this.deliver(text, listener);
      },
    });
  }

  subscribe(subscription: Subscription): void {
    this.socket?.send(JSON.stringify({ action: 'subscribe', subscription }));
  }

  close(): void {
    this.socket?.close();
    this.socket = null;
  }

  private deliver(text: string, listener: SocketListener): void {
    let message: ServerMessage;
    try {
      message = this.parser.parse(text);
    } catch (error) {
      listener.onInvalidFrame(error instanceof Error ? error.message : 'invalid frame');
      return;
    }
    listener.onMessage(message);
  }
}
