import { MarketFeed } from '../api/MarketFeed';
import { ChartPanel } from './ChartPanel';
import { ChartFactory } from './chart/ChartAdapter';
import { useMarketFeed } from './useMarketFeed';

interface AppProps {
  readonly feed: MarketFeed;
  readonly chartFactory: ChartFactory;
}

export function App({ feed, chartFactory }: AppProps) {
  const { connected, snapshot } = useMarketFeed(feed);

  return (
    <main className="page">
      <header className="bar">
        <h1>Trader Assistant</h1>
        {snapshot.isSynthetic() && (
          <span className="label" data-testid="synthetic-label">
            Synthetic data
          </span>
        )}
        <span className={connected ? 'status on' : 'status off'} data-testid="connection-status">
          {connected ? 'connected' : 'disconnected'}
        </span>
      </header>
      <ChartPanel snapshot={snapshot} chartFactory={chartFactory} />
      <span hidden data-testid="marker-times">
        {snapshot.markerTimes()}
      </span>
    </main>
  );
}
