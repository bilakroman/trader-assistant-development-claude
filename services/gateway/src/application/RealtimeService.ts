import { ClientCommand } from '../domain/ClientCommand';
import { ValidationError } from '../domain/errors';
import { LiveMessage } from '../domain/LiveMessage';
import { ServerFrame } from '../domain/ServerFrame';
import { SubscriptionRegistry } from '../domain/SubscriptionRegistry';
import { BoundedOutbox } from './BoundedOutbox';
import { FrameSink, GatewayMetrics, IdGenerator, Logger, SessionConnections } from './ports';

export const CLOSE_GOING_AWAY = 1001;

/** Handle of an open connection returned by RealtimeService.open. */
export class ConnectionHandle {
  constructor(
    readonly id: string,
    readonly sessionId: string,
    private readonly service: RealtimeService,
  ) {}

  receive(text: string): void {
    this.service.receive(this.id, text);
  }

  close(): void {
    this.service.release(this.id);
  }
}

interface OpenConnection {
  readonly sessionId: string;
  readonly outbox: BoundedOutbox;
  readonly sink: FrameSink;
}

/** Subscriptions and fan-out of live messages to the connections that asked for them; each belongs to a session. */
export class RealtimeService implements SessionConnections {
  private readonly registry = new SubscriptionRegistry();
  private readonly connections = new Map<string, OpenConnection>();

  constructor(
    private readonly ids: IdGenerator,
    private readonly logger: Logger,
    private readonly metrics: GatewayMetrics,
    private readonly outboxCapacity: number,
  ) {}

  open(sink: FrameSink, sessionId: string): ConnectionHandle {
    const id = this.ids.next();
    this.connections.set(id, {
      sessionId,
      outbox: new BoundedOutbox(sink, this.outboxCapacity, this.metrics),
      sink,
    });
    this.metrics.connectionOpened();
    this.logger.info('websocket connection opened', { connection_id: id });
    return new ConnectionHandle(id, sessionId, this);
  }

  receive(connectionId: string, text: string): void {
    const connection = this.connections.get(connectionId);
    if (connection === undefined) {
      return;
    }
    try {
      const answer = this.apply(connectionId, ClientCommand.parse(text));
      connection.outbox.enqueue(answer.serialize(), answer.type);
    } catch (error) {
      if (!(error instanceof ValidationError)) {
        throw error;
      }
      const answer = ServerFrame.error('VALIDATION_FAILED', error.message);
      connection.outbox.enqueue(answer.serialize(), answer.type);
    }
  }

  release(connectionId: string): void {
    if (this.connections.delete(connectionId)) {
      this.registry.removeConnection(connectionId);
      this.metrics.connectionClosed();
      this.logger.info('websocket connection closed', { connection_id: connectionId });
    }
  }

  /** Delivers the message to every connection subscribed to its channel, instrument and timeframe. */
  publish(message: LiveMessage): void {
    if (message.subscription === undefined) {
      return;
    }
    for (const connectionId of this.registry.subscribersOf(message.subscription)) {
      this.connections.get(connectionId)?.outbox.enqueue(message.frame, message.type);
    }
  }

  sessionIdsWithConnections(): readonly string[] {
    return [...new Set([...this.connections.values()].map((connection) => connection.sessionId))];
  }

  hasConnections(sessionId: string): boolean {
    return [...this.connections.values()].some((connection) => connection.sessionId === sessionId);
  }

  /** Closes every connection of the session; each one is released when its socket reports the close. */
  closeSession(sessionId: string, code: number, reason: string): void {
    for (const connection of [...this.connections.values()]) {
      if (connection.sessionId === sessionId) {
        connection.sink.close(code, reason);
      }
    }
  }

  /** Closes every connection, used on shutdown. */
  closeAll(): void {
    for (const connection of [...this.connections.values()]) {
      connection.sink.close(CLOSE_GOING_AWAY, 'server shutting down');
    }
  }

  private apply(connectionId: string, command: ClientCommand): ServerFrame {
    if (command.action === 'subscribe') {
      this.registry.add(connectionId, command.subscription);
      return ServerFrame.subscribed(command.subscription);
    }
    if (!this.registry.remove(connectionId, command.subscription)) {
      return ServerFrame.error('UNKNOWN_SUBSCRIPTION', 'no such subscription on this connection');
    }
    return ServerFrame.unsubscribed(command.subscription);
  }
}
