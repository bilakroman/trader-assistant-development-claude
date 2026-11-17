import { describe, expect, it } from 'vitest';
import { ServerMessage, ServerMessageParser } from '../../../src/api/ServerMessage';
import { SocketListener, WebSocketClient } from '../../../src/api/WebSocketClient';
import { ConnectionState } from '../../../src/domain/ConnectionState';
import { ReconnectBackoff } from '../../../src/domain/ReconnectBackoff';
import { ContractSchemas } from '../../support/ContractSchemas';
import { FixedRandom, ManualScheduler } from '../../support/Doubles';
import { FakeSocketFactory } from '../../support/FakeSocketFactory';

class RecordingListener implements SocketListener {
  opened = 0;
  failedAttempts = 0;
  sessionEnded = 0;
  states: string[] = [];
  messages: ServerMessage[] = [];
  invalid: string[] = [];

  onOpen(): void {
    this.opened += 1;
  }
  onMessage(message: ServerMessage): void {
    this.messages.push(message);
  }
  onInvalidFrame(reason: string): void {
    this.invalid.push(reason);
  }
  onConnectionChange(state: ConnectionState): void {
    this.states.push(state.label);
  }
  onAttemptFailed(): void {
    this.failedAttempts += 1;
  }
  onSessionEnded(): void {
    this.sessionEnded += 1;
  }
}

const setup = (random = 0) => {
  const factory = new FakeSocketFactory();
  const scheduler = new ManualScheduler();
  const listener = new RecordingListener();
  const client = new WebSocketClient(
    factory,
    'ws://page/ws',
    new ServerMessageParser(),
    new ReconnectBackoff(new FixedRandom(random)),
    scheduler,
  );
  client.connect(listener);
  return { factory, scheduler, listener, client };
};

describe('WebSocketClient', () => {
  it('opens the socket at the given url and shows reconnecting until it is open', () => {
    const { factory, listener } = setup();

    expect(factory.openedUrl).toBe('ws://page/ws');
    expect(listener.states).toEqual(['reconnecting']);
  });

  it('reports the open socket', () => {
    const { factory, listener } = setup();

    factory.serverOpens();

    expect(listener.opened).toBe(1);
    expect(listener.states).toEqual(['reconnecting', 'connected']);
  });

  it('sends subscribe and unsubscribe frames that satisfy the client message schema', () => {
    const { factory, client } = setup();
    factory.serverOpens();
    const isClientMessage = new ContractSchemas().clientMessage();

    client.subscribe({ channel: 'candles', instrument: 'EURUSD', timeframe: 'M1' });
    client.subscribe({ channel: 'runs' });
    client.unsubscribe({ channel: 'candles', instrument: 'EURUSD', timeframe: 'M1' });

    expect(factory.sent.map((frame) => frame.action)).toEqual([
      'subscribe',
      'subscribe',
      'unsubscribe',
    ]);
    for (const frame of factory.sent) {
      expect(isClientMessage(frame)).toBe(true);
    }
  });

  it('parses frames and reports invalid ones without closing', () => {
    const { factory, listener } = setup();
    factory.serverOpens();

    factory.serverSends({ type: 'subscribed', subscription: { channel: 'runs' } });
    factory.serverSends('{nope');

    expect(listener.messages).toHaveLength(1);
    expect(listener.invalid).toHaveLength(1);
    expect(factory.closed).toBe(false);
  });

  it('after a loss shows reconnecting and reconnects after 1 s, then reports open again', () => {
    const { factory, scheduler, listener } = setup();
    factory.serverOpens();

    factory.serverCloses(1006);

    expect(listener.states.at(-1)).toBe('reconnecting');
    expect(scheduler.pendingDelays).toEqual([1000]);
    scheduler.runNext();
    expect(factory.attempts).toBe(2);
    factory.serverOpens();
    expect(listener.opened).toBe(2);
    expect(listener.states.at(-1)).toBe('connected');
  });

  it('retries with 1 s, 2 s, 4 s, 8 s, then 15 s, and shows disconnected after three failures', () => {
    const { factory, scheduler, listener } = setup();
    factory.serverOpens();
    factory.serverCloses(1006);
    const delays: number[] = [];

    for (let failure = 1; failure <= 5; failure += 1) {
      delays.push(scheduler.runNext());
      factory.serverCloses(1006);
      expect(listener.states.at(-1)).toBe(failure < 3 ? 'reconnecting' : 'disconnected');
    }
    delays.push(scheduler.runNext());

    expect(delays).toEqual([1000, 2000, 4000, 8000, 15000, 15000]);
    expect(listener.failedAttempts).toBe(5);
  });

  it('keeps trying without a limit', () => {
    const { factory, scheduler } = setup();
    factory.serverOpens();
    factory.serverCloses(1006);

    for (let attempt = 0; attempt < 30; attempt += 1) {
      scheduler.runNext();
      factory.serverCloses(1006);
    }

    expect(factory.attempts).toBe(31);
    expect(scheduler.pendingDelays).toHaveLength(1);
  });

  it('starts the backoff over after a successful reconnection', () => {
    const { factory, scheduler } = setup();
    factory.serverOpens();
    factory.serverCloses(1006);
    scheduler.runNext();
    factory.serverCloses(1006);
    scheduler.runNext();
    factory.serverOpens();

    factory.serverCloses(1013);

    expect(scheduler.pendingDelays).toEqual([1000]);
  });

  it('reconnects after every close code except 4401', () => {
    for (const code of [1000, 1001, 1006, 1013]) {
      const { factory, scheduler } = setup();
      factory.serverOpens();

      factory.serverCloses(code);

      expect(scheduler.pendingDelays).toHaveLength(1);
    }
  });

  it('does not reconnect after 4401 and reports the end of the session', () => {
    const { factory, scheduler, listener } = setup();
    factory.serverOpens();

    factory.serverCloses(4401);

    expect(listener.sessionEnded).toBe(1);
    expect(scheduler.pendingDelays).toEqual([]);
    expect(factory.attempts).toBe(1);
  });

  it('adds up to 20 % jitter to the delay', () => {
    const { factory, scheduler } = setup(0.5);
    factory.serverOpens();

    factory.serverCloses(1006);

    expect(scheduler.pendingDelays).toEqual([1100]);
  });

  it('does not reconnect after close() and cancels a pending attempt', () => {
    const { factory, scheduler, client } = setup();
    factory.serverOpens();
    factory.serverCloses(1006);

    client.close();

    expect(scheduler.pendingDelays).toEqual([]);
  });

  it('ignores what a socket that was replaced still says', () => {
    const { factory, scheduler, listener } = setup();
    factory.serverOpens();
    const first = factory.latest;
    factory.serverCloses(1006);
    scheduler.runNext();

    first.serverSends({ type: 'subscribed', subscription: { channel: 'runs' } });

    expect(listener.messages).toHaveLength(0);
  });
});
