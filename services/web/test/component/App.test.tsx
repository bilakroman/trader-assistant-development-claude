// @vitest-environment jsdom
import { act, cleanup, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { MarketFeed } from '../../src/api/MarketFeed';
import { RestClient } from '../../src/api/RestClient';
import { ServerMessageParser } from '../../src/api/ServerMessage';
import { WebSocketClient } from '../../src/api/WebSocketClient';
import { MarketSnapshot } from '../../src/domain/MarketSnapshot';
import { ChartAdapter } from '../../src/ui/chart/ChartAdapter';
import { App } from '../../src/ui/App';
import { ContractSchemas } from '../support/ContractSchemas';
import { FakeFetcher } from '../support/FakeFetcher';
import { FakeSocketFactory } from '../support/FakeSocketFactory';
import { Fixtures } from '../support/fixtures';

class RecordingChart implements ChartAdapter {
  drawn: MarketSnapshot = MarketSnapshot.empty();
  disposed = false;

  draw(snapshot: MarketSnapshot): void {
    this.drawn = snapshot;
  }
  dispose(): void {
    this.disposed = true;
  }
}

/** An in-memory gateway: serves the fixture history and pushes the fixture frames. */
class MockGateway {
  readonly sockets = new FakeSocketFactory();
  readonly fetcher = new FakeFetcher();
  readonly chart = new RecordingChart();
  private readonly isServerMessage = new ContractSchemas().serverMessage();

  feed(): MarketFeed {
    return new MarketFeed(
      new RestClient(this.fetcher),
      new WebSocketClient(this.sockets, 'ws://page/ws', new ServerMessageParser()),
      { instrument: 'EURUSD', timeframe: 'M1' },
    );
  }

  acceptConnection(): void {
    this.sockets.serverOpens();
    this.sockets.serverConfirmsSubscriptions();
  }

  serveHistory(): void {
    this.fetcher.respond(200, Fixtures.history());
  }

  push(frame: unknown): void {
    expect(this.isServerMessage(frame)).toBe(true);
    this.sockets.serverSends(frame);
  }
}

const history = Fixtures.history().items;
const lastHistory = history[history.length - 1];
const [updateOfLast, newCandle, markerEvent] = Fixtures.liveFrames();

const renderApp = (gateway: MockGateway) =>
  render(<App feed={gateway.feed()} chartFactory={() => gateway.chart} />);

const chartAttribute = (name: string): string | null =>
  screen.getByTestId('chart').getAttribute(name);

afterEach(cleanup);

describe('App against the mock gateway', () => {
  it('starts disconnected with an empty chart', () => {
    renderApp(new MockGateway());

    expect(screen.getByTestId('connection-status').textContent).toBe('disconnected');
    expect(chartAttribute('data-candle-count')).toBe('0');
    expect(screen.queryByTestId('synthetic-label')).toBeNull();
  });

  it('shows connected once the socket is open', () => {
    const gateway = new MockGateway();
    renderApp(gateway);

    act(() => {
      gateway.acceptConnection();
    });

    expect(screen.getByTestId('connection-status').textContent).toBe('connected');
  });

  it('shows disconnected after the socket closed', () => {
    const gateway = new MockGateway();
    renderApp(gateway);
    act(() => {
      gateway.acceptConnection();
      gateway.sockets.serverCloses();
    });

    expect(screen.getByTestId('connection-status').textContent).toBe('disconnected');
  });

  it('draws the fixture candles with the synthetic label and no marker', async () => {
    const gateway = new MockGateway();
    renderApp(gateway);
    act(() => {
      gateway.acceptConnection();
    });

    await act(async () => {
      gateway.serveHistory();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(chartAttribute('data-candle-count')).toBe(String(history.length));
    });
    expect(chartAttribute('data-last-open-time')).toBe(lastHistory?.open_time);
    expect(chartAttribute('data-last-close')).toBe(lastHistory?.close);
    expect(chartAttribute('data-marker-count')).toBe('0');
    expect(screen.getByTestId('marker-times').textContent).toBe('');
    expect(screen.getByTestId('synthetic-label').textContent).toBe('Synthetic data');
  });

  it('keeps the attributes in sync with what was handed to the chart', async () => {
    const gateway = new MockGateway();
    renderApp(gateway);
    act(() => {
      gateway.acceptConnection();
    });
    await act(async () => {
      gateway.serveHistory();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(gateway.chart.drawn.candleCount).toBe(history.length);
    });
    expect(chartAttribute('data-candle-count')).toBe(String(gateway.chart.drawn.candleCount));
    expect(chartAttribute('data-last-close')).toBe(gateway.chart.drawn.lastClose());
  });

  it('applies live frames: updated candle, new candle and one marker', async () => {
    const gateway = new MockGateway();
    renderApp(gateway);
    act(() => {
      gateway.acceptConnection();
    });
    await act(async () => {
      gateway.serveHistory();
      await Promise.resolve();
    });

    act(() => {
      gateway.push(updateOfLast);
      gateway.push(newCandle);
      gateway.push(markerEvent);
    });

    const newest = (newCandle?.payload ?? {}) as { open_time: string; close: string };
    const markerTime = (markerEvent?.payload ?? {}) as { event_time: string };
    expect(chartAttribute('data-candle-count')).toBe(String(history.length + 1));
    expect(chartAttribute('data-last-open-time')).toBe(newest.open_time);
    expect(chartAttribute('data-last-close')).toBe(newest.close);
    expect(chartAttribute('data-marker-count')).toBe('1');
    expect(screen.getByTestId('marker-times').textContent).toBe(markerTime.event_time);
    expect(gateway.chart.drawn.markerCount).toBe(1);
  });

  it('applies frames pushed while the history was loading, after the history', async () => {
    const gateway = new MockGateway();
    renderApp(gateway);
    act(() => {
      gateway.acceptConnection();
      gateway.push(markerEvent);
      gateway.push(updateOfLast);
    });
    expect(chartAttribute('data-candle-count')).toBe('0');

    await act(async () => {
      gateway.serveHistory();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(chartAttribute('data-marker-count')).toBe('1');
    });
    expect(chartAttribute('data-candle-count')).toBe(String(history.length));
  });

  it('stops the feed and disposes the chart on unmount', () => {
    const gateway = new MockGateway();
    const view = renderApp(gateway);

    view.unmount();

    expect(gateway.sockets.closed).toBe(true);
    expect(gateway.chart.disposed).toBe(true);
  });
});
