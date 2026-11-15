import { ClientCommand } from '../domain/ClientCommand';
import { ValidationError } from '../domain/errors';
import { LiveMessage } from '../domain/LiveMessage';
import { ServerFrame } from '../domain/ServerFrame';
import { SubscriptionRegistry } from '../domain/SubscriptionRegistry';
import { BoundedOutbox } from './BoundedOutbox';
import { FrameSink, IdGenerator, Logger } from './ports';

export const CLOSE_GOING_AWAY = 1001;

/** Handle of an open connection returned by RealtimeService.open. */
export class ConnectionHandle {
  constructor(
    readonly id: string,
    private readonly service: RealtimeService,
  ) {}

  receive(text: string): void {
    this.service.receive(this.id, text);
  }

  close(): void {
    this.service.release(this.id);
  }
}

/** Subscriptions and fan-out of live messages to the connections that asked for them. */
export class RealtimeService {
  private readonly registry = new SubscriptionRegistry();
  private readonly connections = new Map<string, { outbox: BoundedOutbox; sink: FrameSink }>();

  constructor(
    private readonly ids: IdGenerator,
    private readonly logger: Logger,
    private readonly outboxCapacity: number,
  ) {}

  open(sink: FrameSink): ConnectionHandle {
    const id = this.ids.next();
    this.connections.set(id, { outbox: new BoundedOutbox(sink, this.outboxCapacity), sink });
    this.logger.info('websocket connection opened', { connection_id: id });
    return new ConnectionHandle(id, this);
  }

  receive(connectionId: string, text: string): void {
    const connection = this.connections.get(connectionId);
    if (connection === undefined) {
      return;
    }
    try {
      connection.outbox.enqueue(this.apply(connectionId, ClientCommand.parse(text)).serialize());
    } catch (error) {
      if (!(error instanceof ValidationError)) {
        throw error;
      }
      connection.outbox.enqueue(ServerFrame.error('VALIDATION_FAILED', error.message).serialize());
    }
  }

  release(connectionId: string): void {
    if (this.connections.delete(connectionId)) {
      this.registry.removeConnection(connectionId);
      this.logger.info('websocket connection closed', { connection_id: connectionId });
    }
  }

  /** Delivers the message to every connection subscribed to its channel, instrument and timeframe. */
  publish(message: LiveMessage): void {
    if (message.subscription === undefined) {
      return;
    }
    for (const connectionId of this.registry.subscribersOf(message.subscription)) {
      this.connections.get(connectionId)?.outbox.enqueue(message.frame);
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
