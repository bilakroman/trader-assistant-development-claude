import { ConnectionState } from '../domain/ConnectionState';
import { ReconnectBackoff } from '../domain/ReconnectBackoff';
import { ScheduledCall, Scheduler } from './Scheduler';
import { SocketFactory, SocketPort } from './SocketPort';
import { ServerMessage, ServerMessageParser, Subscription } from './ServerMessage';

/** Close code of the gateway for an ended session (ws-protocol.md, Close codes). */
const SESSION_ENDED_CODE = 4401;

export interface SocketListener {
  /** The socket is open, on the first connection and after every reconnection. */
  onOpen(): void;
  onMessage(message: ServerMessage): void;
  onInvalidFrame(reason: string): void;
  onConnectionChange(state: ConnectionState): void;
  /** An attempt to connect ended without an open socket. */
  onAttemptFailed(): void;
  /** Close code 4401: the session ended; the client does not reconnect. */
  onSessionEnded(): void;
}

/**
 * Client of the gateway WebSocket (contracts/ws-protocol.md). Reconnects with exponential backoff
 * after any close except 4401, without a limit on attempts.
 */
export class WebSocketClient {
  private socket: SocketPort | null = null;
  private listener: SocketListener | null = null;
  private state = ConnectionState.idle();
  private pendingRetry: ScheduledCall | null = null;
  private opened = false;
  private failedAttempts = 0;

  constructor(
    private readonly factory: SocketFactory,
    private readonly url: string,
    private readonly parser: ServerMessageParser,
    private readonly backoff: ReconnectBackoff,
    private readonly scheduler: Scheduler,
  ) {}

  connect(listener: SocketListener): void {
    this.listener = listener;
    this.state = ConnectionState.connecting();
    listener.onConnectionChange(this.state);
    this.openSocket();
  }

  subscribe(subscription: Subscription): void {
    this.socket?.send(JSON.stringify({ action: 'subscribe', subscription }));
  }

  unsubscribe(subscription: Subscription): void {
    this.socket?.send(JSON.stringify({ action: 'unsubscribe', subscription }));
  }

  /** Closes for good: no reconnection follows. */
  close(): void {
    this.listener = null;
    this.pendingRetry?.cancel();
    this.pendingRetry = null;
    this.socket?.close();
    this.socket = null;
  }

  private openSocket(): void {
    this.opened = false;
    const socket = this.factory.open(this.url, {
      onOpen: () => {
        this.handleOpen(socket);
      },
      onClose: (code: number) => {
        this.handleClose(socket, code);
      },
      onMessage: (text: string) => {
        this.deliver(socket, text);
      },
    });
    this.socket = socket;
  }

  private handleOpen(socket: SocketPort): void {
    if (socket !== this.socket) {
      return;
    }
    this.opened = true;
    this.failedAttempts = 0;
    this.state = ConnectionState.connected();
    this.listener?.onConnectionChange(this.state);
    this.listener?.onOpen();
  }

  private handleClose(socket: SocketPort, code: number): void {
    if (socket !== this.socket || this.listener === null) {
      return;
    }
    this.socket = null;
    if (code === SESSION_ENDED_CODE) {
      this.state = ConnectionState.idle();
      this.listener.onConnectionChange(this.state);
      this.listener.onSessionEnded();
      return;
    }
    if (this.opened) {
      this.state = ConnectionState.connecting();
      this.listener.onConnectionChange(this.state);
    } else {
      this.failedAttempts += 1;
      this.state = this.state.afterFailedAttempt();
      this.listener.onConnectionChange(this.state);
      this.listener.onAttemptFailed();
    }
    this.scheduleReconnect();
  }

  private scheduleReconnect(): void {
    const delay = this.backoff.delayMs(this.failedAttempts);
    this.pendingRetry = this.scheduler.schedule(() => {
      this.pendingRetry = null;
      this.openSocket();
    }, delay);
  }

  private deliver(socket: SocketPort, text: string): void {
    if (socket !== this.socket) {
      return;
    }
    let message: ServerMessage;
    try {
      message = this.parser.parse(text);
    } catch (error) {
      this.listener?.onInvalidFrame(error instanceof Error ? error.message : 'invalid frame');
      return;
    }
    this.listener?.onMessage(message);
  }
}
