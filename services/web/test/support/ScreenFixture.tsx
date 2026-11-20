import { act, render, screen } from '@testing-library/react';
import { Workspace } from '../../src/api/Workspace';
import { KeyValueStore, TimeframeMemory } from '../../src/api/TimeframeMemory';
import { MarketSnapshot } from '../../src/domain/MarketSnapshot';
import { Timeframe } from '../../src/domain/Timeframe';
import { ChartAdapter } from '../../src/ui/chart/ChartAdapter';
import { WorkspaceScreen } from '../../src/ui/WorkspaceScreen';
import { PageHarness } from './PageHarness';

/** Keeps what the page remembers in memory. */
class MemoryStore implements KeyValueStore {
  readonly values = new Map<string, string>();

  read(key: string): string | null {
    return this.values.get(key) ?? null;
  }

  write(key: string, value: string): void {
    this.values.set(key, value);
  }
}

/** A chart that records what it was asked to draw. */
export class StubChart implements ChartAdapter {
  snapshot = MarketSnapshot.empty();
  disposed = false;

  draw(snapshot: MarketSnapshot): void {
    this.snapshot = snapshot;
  }

  dispose(): void {
    this.disposed = true;
  }
}

/** The workspace screen on a stub gateway, a fake socket and a stub chart, with helpers to read it. */
export class ScreenFixture {
  readonly harness = new PageHarness();
  readonly chart = new StubChart();
  readonly store = new MemoryStore();
  readonly timeframes = new TimeframeMemory(this.store);
  private opened: Workspace | null = null;

  /** Renders the screen on the remembered timeframe and plays a connection that loads everything. */
  async open(): Promise<void> {
    const workspace = this.harness.workspace(this.timeframes.restore());
    this.opened = workspace;
    render(
      <WorkspaceScreen
        workspace={workspace}
        chartFactory={() => this.chart}
        timeframes={this.timeframes}
        timeZone="UTC"
        onLogout={() => undefined}
        onSessionEnded={() => undefined}
      />,
    );
    await this.settleAfter(() => {
      this.harness.sockets.serverOpens();
      this.harness.sockets.serverConfirmsSubscriptions();
    });
  }

  /** Runs a step (server frame, click, clock) and lets every promise and render settle. */
  async settleAfter(step: () => void): Promise<void> {
    await act(async () => {
      step();
      await this.harness.settle();
    });
  }

  /** Server answers pending subscribe and unsubscribe requests. */
  async confirmSubscriptions(): Promise<void> {
    await this.settleAfter(() => {
      this.harness.sockets.serverConfirmsSubscriptions();
    });
  }

  async serverSends(frame: unknown): Promise<void> {
    await this.settleAfter(() => {
      this.harness.sockets.serverSends(frame);
    });
  }

  /** The 10 s source poll fires. */
  async pollSource(): Promise<void> {
    await this.settleAfter(() => {
      this.harness.scheduler.runNext();
    });
  }

  /** Time passes and the once-a-second refresh of the page runs. */
  async elapse(milliseconds: number): Promise<void> {
    await this.settleAfter(() => {
      this.harness.clock.advance(milliseconds);
      this.opened?.feed.refresh();
    });
  }

  async select(timeframe: Timeframe): Promise<void> {
    await this.settleAfter(() => {
      screen.getByTestId(`timeframe-${timeframe.name}`).click();
    });
    await this.confirmSubscriptions();
  }

  /** Text of an element, or null when the page does not show it. */
  text(testId: string): string | null {
    return screen.queryByTestId(testId)?.textContent ?? null;
  }

  attribute(testId: string, name: string): string | null {
    return screen.queryByTestId(testId)?.getAttribute(name) ?? null;
  }

  visible(testId: string): boolean {
    return screen.queryByTestId(testId) !== null;
  }
}
