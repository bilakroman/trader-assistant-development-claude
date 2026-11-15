import { MarketSnapshot } from '../../domain/MarketSnapshot';

/** Port to the charting library; the only place where decimal strings become numbers. */
export interface ChartAdapter {
  draw(snapshot: MarketSnapshot): void;
  dispose(): void;
}

export type ChartFactory = (container: HTMLElement) => ChartAdapter;
