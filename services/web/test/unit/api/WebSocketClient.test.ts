import { describe, expect, it } from 'vitest';
import { ServerMessage, ServerMessageParser } from '../../../src/api/ServerMessage';
import { SocketListener, WebSocketClient } from '../../../src/api/WebSocketClient';
import { ContractSchemas } from '../../support/ContractSchemas';
import { FakeSocketFactory } from '../../support/FakeSocketFactory';

class RecordingListener implements SocketListener {
  opened = 0;
  closed = 0;
  messages: ServerMessage[] = [];
  invalid: string[] = [];

  onOpen(): void {
    this.opened += 1;
  }
  onClose(): void {
    this.closed += 1;
  }
  onMessage(message: ServerMessage): void {
    this.messages.push(message);
  }
  onInvalidFrame(reason: string): void {
    this.invalid.push(reason);
  }
}

const setup = () => {
  const factory = new FakeSocketFactory();
  const listener = new RecordingListener();
  const client = new WebSocketClient(factory, 'ws://page/ws', new ServerMessageParser());
  client.connect(listener);
  return { factory, listener, client };
};

describe('WebSocketClient', () => {
  it('opens the socket at the given url', () => {
    expect(setup().factory.openedUrl).toBe('ws://page/ws');
  });

  it('reports open and close to the listener', () => {
    const { factory, listener } = setup();

    factory.serverOpens();
    factory.serverCloses();

    expect([listener.opened, listener.closed]).toEqual([1, 1]);
  });

  it('sends subscribe frames that satisfy the client message schema', () => {
    const { factory, client } = setup();
    const isClientMessage = new ContractSchemas().clientMessage();

    client.subscribe({ channel: 'candles', instrument: 'EURUSD', timeframe: 'M1' });
    client.subscribe({ channel: 'strategy_events', instrument: 'EURUSD', timeframe: 'M1' });

    expect(factory.sent).toHaveLength(2);
    expect(factory.sent.every((frame) => isClientMessage(frame))).toBe(true);
  });

  it('hands parsed messages to the listener', () => {
    const { factory, listener } = setup();

    factory.serverSends({
      type: 'subscribed',
      subscription: { channel: 'candles', instrument: 'EURUSD', timeframe: 'M1' },
    });

    expect(listener.messages).toEqual([{ kind: 'subscribed', channel: 'candles' }]);
  });

  it('reports an invalid frame and keeps going', () => {
    const { factory, listener } = setup();

    factory.serverSends('not json');
    factory.serverSends({ type: 'subscribed', subscription: { channel: 'candles' } });

    expect(listener.invalid).toHaveLength(1);
    expect(listener.messages).toHaveLength(1);
  });

  it('closes the socket', () => {
    const { factory, client } = setup();

    client.close();

    expect(factory.closed).toBe(true);
  });
});
