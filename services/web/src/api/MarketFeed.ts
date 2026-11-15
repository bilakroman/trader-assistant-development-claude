import { CandleSeries } from '../domain/CandleSeries';
import { EventLog } from '../domain/EventLog';
import { MarketSnapshot } from '../domain/MarketSnapshot';
import { RestClient } from './RestClient';
import { ServerMessage, Channel } from './ServerMessage';
import { SocketListener, WebSocketClient } from './WebSocketClient';

export interface FeedObserver {
  onConnectionChange(connected: boolean): void;
  onSnapshot(snapshot: MarketSnapshot): void;
}

export interface FeedTarget {
  readonly instrument: string;
  readonly timeframe: string;
}

const CHANNELS: readonly Channel[] = ['candles', 'strategy_events'];

type Phase = 'idle' | 'subscribing' | 'loading' | 'live' | 'stopped';

/**
 * Implements the page loading order of ws-protocol.md: subscribe, buffer, load the REST history
 * once both subscriptions are confirmed, draw it, apply the buffer, then apply live messages.
 */
export class MarketFeed implements SocketListener {
  private readonly series: CandleSeries;
  private readonly log = new EventLog();
  private readonly confirmed = new Set<string>();
  private buffer: ServerMessage[] = [];
  private phase: Phase = 'idle';
  private observer: FeedObserver | null = null;

  constructor(
    private readonly rest: RestClient,
    private readonly socket: WebSocketClient,
    private readonly target: FeedTarget,
  ) {
    this.series = new CandleSeries(target.instrument, target.timeframe);
  }

  start(observer: FeedObserver): void {
    this.observer = observer;
    this.confirmed.clear();
    this.buffer = [];
    this.phase = 'subscribing';
    this.socket.connect(this);
  }

  stop(): void {
    this.phase = 'stopped';
    this.socket.close();
    this.observer = null;
  }

  onOpen(): void {
    this.observer?.onConnectionChange(true);
    for (const channel of CHANNELS) {
      this.socket.subscribe({ channel, ...this.target });
    }
  }

  onClose(): void {
    this.observer?.onConnectionChange(false);
  }

  onInvalidFrame(): void {
    // A malformed frame carries nothing to draw; the connection stays open (ws-protocol.md).
  }

  onMessage(message: ServerMessage): void {
    switch (message.kind) {
      case 'subscribed':
        this.confirmSubscription(message.channel);
        return;
      case 'candle':
      case 'strategy_event':
        this.receive(message);
        return;
      default:
        return;
    }
  }

  private confirmSubscription(channel: string): void {
    this.confirmed.add(channel);
    if (this.phase === 'subscribing' && CHANNELS.every((name) => this.confirmed.has(name))) {
      this.phase = 'loading';
      void this.loadHistory();
    }
  }

  private receive(message: ServerMessage): void {
    if (this.phase === 'live') {
      this.apply(message);
      this.publish();
      return;
    }
    this.buffer.push(message);
  }

  private async loadHistory(): Promise<void> {
    try {
      const history = await this.rest.fetchCandles(this.target.instrument, this.target.timeframe);
      if (this.phase !== 'loading') {
        return;
      }
      this.series.applyAll(history);
    } catch {
      this.socket.close();
      this.observer?.onConnectionChange(false);
      this.phase = 'stopped';
      return;
    }
    for (const message of this.buffer) {
      this.apply(message);
    }
    this.buffer = [];
    this.phase = 'live';
    this.publish();
  }

  private apply(message: ServerMessage): void {
    if (message.kind === 'candle') {
      this.series.apply(message.candle);
    } else if (message.kind === 'strategy_event') {
      this.log.add(message.event);
    }
  }

  private publish(): void {
    this.observer?.onSnapshot(MarketSnapshot.of(this.series, this.log));
  }
}
